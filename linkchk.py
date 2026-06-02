#!/usr/bin/env python3
"""linkchk — check links in markdown files.

Scans markdown (.md) files, extracts all links, and checks whether
they are reachable. External HTTP(S) links get a HEAD request;
internal file/anchor references are checked against the filesystem.

Usage:
  python3 linkchk.py [files...]
  python3 linkchk.py --all          # scan all .md files under current dir
  python3 linkchk.py --json         # JSON output
  python3 linkchk.py --skip https://example.com  # skip specific URLs
"""

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


# Regex patterns for markdown links
# Inline: [text](url) or [text](url "title")
RE_INLINE = re.compile(r'\[(?P<text>[^\]]*)\]\((?P<url>[^\s\)]+)(?:\s+"[^"]*")?\)')
# Reference-style: [text][ref] or [text][]
RE_REF_SHORT = re.compile(r'\[(?P<text>[^\]]+)\]\[\]')
RE_REF_LONG = re.compile(r'\[(?P<text>[^\]]+)\]\[(?P<ref>[^\]]+)\]')
# Reference definition: [ref]: url
RE_REF_DEF = re.compile(r'^\s*\[(?P<ref>[^\]]+)\]:\s*(?P<url>\S+)', re.MULTILINE)
# Anchor links starting with #
RE_ANCHOR = re.compile(r'^#')

HTTP_TIMEOUT = 10
MAX_WORKERS = 10


def find_markdown_files(paths: list[str], recursive: bool = True) -> list[Path]:
    """Resolve file paths: if a directory, scan for .md files."""
    result = []
    for p in paths:
        pp = Path(p)
        if pp.is_file() and pp.suffix == '.md':
            result.append(pp.resolve())
        elif pp.is_dir():
            pattern = '**/*.md' if recursive else '*.md'
            for m in sorted(pp.glob(pattern)):
                result.append(m.resolve())
        elif pp.suffix == '.md':
            # might not exist yet, let caller handle
            result.append(pp.resolve())
    return result


def extract_links(text: str, source_path: Path) -> list[dict]:
    # Strip fenced code blocks before link extraction
    clean = __import__("re").sub(r"```.*?```", "", text, flags=__import__("re").DOTALL)
    """Extract all links from markdown text with line numbers."""
    lines = clean.split('\n')
    links = []
    
    # First pass: collect reference definitions
    refs = {}  # ref_name -> url
    for lineno, line in enumerate(lines, 1):
        m = RE_REF_DEF.match(line)
        if m:
            ref_name = m.group('ref').lower()
            refs[ref_name] = {
                'url': m.group('url'),
                'lineno': lineno,
                'line': line.strip(),
            }
    
    # Second pass: find inline links
    for lineno, line in enumerate(lines, 1):
        for m in RE_INLINE.finditer(line):
            url = m.group('url')
            text_content = m.group('text')
            links.append({
                'url': url,
                'text': text_content,
                'lineno': lineno,
                'line': line.strip()[:120],
                'type': 'inline',
            })
        
        # Reference-style [text][]
        for m in RE_REF_SHORT.finditer(line):
            text_content = m.group('text')
            ref_key = text_content.lower()
            if ref_key in refs:
                links.append({
                    'url': refs[ref_key]['url'],
                    'text': text_content,
                    'lineno': lineno,
                    'line': line.strip()[:120],
                    'type': 'reference',
                })
        
        # Reference-style [text][ref]
        for m in RE_REF_LONG.finditer(line):
            text_content = m.group('text')
            ref_key = m.group('ref').lower()
            if ref_key in refs:
                links.append({
                    'url': refs[ref_key]['url'],
                    'text': text_content,
                    'lineno': lineno,
                    'line': line.strip()[:120],
                    'type': 'reference',
                })
    
    return links


def classify_link(url: str) -> str:
    """Classify a link: http, file, anchor, mailto, etc."""
    if url.startswith(('http://', 'https://')):
        return 'http'
    if url.startswith('#'):
        return 'anchor'
    if url.startswith('mailto:'):
        return 'mailto'
    if url.startswith('file://'):
        return 'file'
    return 'relative'


def check_http_url(url: str) -> dict:
    """Check if an HTTP URL is reachable via HEAD request."""
    result = {
        'url': url,
        'status': 'unknown',
        'status_code': None,
        'error': None,
        'elapsed': 0,
    }
    start = time.time()
    try:
        req = Request(url, method='HEAD')
        req.add_header('User-Agent', 'linkchk/1.0')
        resp = urlopen(req, timeout=HTTP_TIMEOUT)
        result['status_code'] = resp.status
        result['status'] = 'ok' if resp.status < 400 else 'broken'
        result['elapsed'] = time.time() - start
    except HTTPError as e:
        result['status_code'] = e.code
        result['status'] = 'broken' if e.code >= 400 else 'ok'
        result['error'] = str(e)
        result['elapsed'] = time.time() - start
    except URLError as e:
        result['status'] = 'error'
        result['error'] = str(e.reason)
        result['elapsed'] = time.time() - start
    except Exception as e:
        result['status'] = 'error'
        result['error'] = str(e)
        result['elapsed'] = time.time() - start
    return result


def check_file_link(url: str, source_dir: Path) -> dict:
    """Check if a file link exists relative to source file's directory."""
    result = {
        'url': url,
        'status': 'unknown',
        'status_code': None,
        'error': None,
        'elapsed': 0,
    }
    # Remove anchor/fragment
    target = url.split('#')[0]
    if not target:
        result['status'] = 'ok'
        result['status_code'] = 0
        return result
    
    target_path = (source_dir / target).resolve()
    if target_path.exists():
        result['status'] = 'ok'
        result['status_code'] = 0
    else:
        result['status'] = 'broken'
        result['error'] = f'File not found: {target_path}'
        result['status_code'] = 404
    return result


def check_anchor(url: str, text: str, source_path: Path) -> dict:
    """Check if an anchor (#section) exists in the source file."""
    result = {
        'url': url,
        'status': 'unknown',
        'status_code': None,
        'error': None,
        'elapsed': 0,
    }
    anchor = url[1:]  # remove the #
    try:
        content = source_path.read_text(encoding='utf-8', errors='replace')
        # Check for heading matching the anchor
        # GitHub-style anchors: headings get slugified
        anchor_slug = re.sub(r'[^a-zA-Z0-9\u4e00-\u9fff_-]', '-', anchor.lower()).strip('-')
        # Look for headings
        for line in content.split('\n'):
            heading_match = re.match(r'^#{1,6}\s+(.+)$', line)
            if heading_match:
                heading_text = heading_match.group(1).strip()
                heading_slug = re.sub(r'[^a-zA-Z0-9\u4e00-\u9fff_-]', '-', heading_text.lower()).strip('-')
                if heading_slug == anchor_slug:
                    result['status'] = 'ok'
                    result['status_code'] = 0
                    return result
        # Also check raw <a name="..."> or <a id="...">
        if re.search(r'<a\s+(?:name|id)="' + re.escape(anchor) + '"', content):
            result['status'] = 'ok'
            result['status_code'] = 0
            return result
        
        result['status'] = 'broken'
        result['error'] = f'Anchor not found: #{anchor}'
        result['status_code'] = 404
    except Exception as e:
        result['status'] = 'error'
        result['error'] = str(e)
    return result


def check_link(link: dict, source_path: Path) -> dict:
    """Check a single link and return result with metadata."""
    url = link['url']
    link_type = classify_link(url)
    source_dir = source_path.parent
    
    check_result = None
    if link_type == 'http':
        check_result = check_http_url(url)
    elif link_type == 'anchor':
        check_result = check_anchor(url, link['text'], source_path)
    elif link_type in ('relative', 'file'):
        check_result = check_file_link(url, source_dir)
    else:
        # mailto, etc — skip
        check_result = {'url': url, 'status': 'skipped', 'status_code': None, 'error': None, 'elapsed': 0}
    
    if check_result is None:
        check_result = {'url': url, 'status': 'unknown', 'status_code': None, 'error': None, 'elapsed': 0}
    
    check_result['file'] = str(source_path)
    check_result['lineno'] = link['lineno']
    check_result['link_text'] = link['text']
    check_result['type'] = link_type
    return check_result


def check_markdown_file(filepath: Path, skip_patterns: list[str] | None = None) -> list[dict]:
    """Check all links in a single markdown file."""
    try:
        text = filepath.read_text(encoding='utf-8', errors='replace')
    except Exception as e:
        return [{'file': str(filepath), 'url': '', 'status': 'error', 'error': f'Cannot read file: {e}'}]
    
    links = extract_links(text, filepath)
    if skip_patterns:
        links = [l for l in links if not any(s in l['url'] for s in skip_patterns)]
    
    results = []
    for link in links:
        results.append(check_link(link, filepath))
    
    return results


def format_results_text(results: list[dict]) -> str:
    """Format results as human-readable text."""
    lines = []
    
    # Group by file
    by_file = {}
    for r in results:
        by_file.setdefault(r['file'], []).append(r)
    
    broken_count = 0
    ok_count = 0
    skipped_count = 0
    error_count = 0
    
    for filepath in sorted(by_file.keys()):
        file_results = by_file[filepath]
        lines.append(f'\n--- {filepath} ---')
        
        for r in file_results:
            status = r['status']
            url = r['url']
            lineno = r['lineno']
            
            if status == 'ok':
                ok_count += 1
                continue  # don't show OK links in verbose mode by default
            elif status == 'broken':
                broken_count += 1
                lines.append(f'  [BROKEN] line {lineno}: {url}')
                if r.get('error'):
                    lines.append(f'           {r["error"]}')
            elif status == 'error':
                error_count += 1
                lines.append(f'  [ERROR] line {lineno}: {url}')
                if r.get('error'):
                    lines.append(f'          {r["error"]}')
            elif status == 'skipped':
                skipped_count += 1
    
    # Summary
    total = len(results)
    lines.append(f'\n--- Summary ---')
    lines.append(f'Total links: {total}')
    lines.append(f'OK: {ok_count}')
    lines.append(f'Broken: {broken_count}')
    lines.append(f'Errors: {error_count}')
    lines.append(f'Skipped: {skipped_count}')
    
    return '\n'.join(lines)


def format_results_json(results: list[dict]) -> str:
    """Format results as JSON."""
    return json.dumps({
        'tool': 'linkchk',
        'results': results,
        'summary': {
            'total': len(results),
            'ok': sum(1 for r in results if r['status'] == 'ok'),
            'broken': sum(1 for r in results if r['status'] == 'broken'),
            'error': sum(1 for r in results if r['status'] == 'error'),
            'skipped': sum(1 for r in results if r['status'] == 'skipped'),
        }
    }, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(
        description='linkchk - check links in markdown files',
    )
    parser.add_argument('files', nargs='*', help='Markdown files or directories to check')
    parser.add_argument('--all', '-a', action='store_true', help='Scan all .md files under current directory')
    parser.add_argument('--json', '-j', action='store_true', help='JSON output')
    parser.add_argument('--skip', '-s', action='append', default=[], help='Skip URLs containing this pattern')
    parser.add_argument('--verbose', '-v', action='store_true', help='Show all links including OK ones')
    
    args = parser.parse_args()
    
    # Determine files to check
    if args.all:
        files = find_markdown_files(['.'])
    elif args.files:
        files = find_markdown_files(args.files)
    else:
        files = find_markdown_files(['.'])
    
    if not files:
        print('No markdown files found.', file=sys.stderr)
        sys.exit(0)
    
    # Check each file
    all_results = []
    for f in files:
        all_results.extend(check_markdown_file(f, args.skip))
    
    # Output
    if args.json:
        print(format_results_json(all_results))
    else:
        output = format_results_text(all_results)
        print(output)
        # Exit with error if any broken links found
        broken = sum(1 for r in all_results if r['status'] == 'broken')
        if broken > 0:
            sys.exit(1)


if __name__ == '__main__':
    main()
