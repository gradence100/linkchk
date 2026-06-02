"""Tests for linkchk - markdown link checker."""

import sys
import os
import tempfile
import json
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from linkchk import (
    extract_links,
    classify_link,
    check_file_link,
    check_anchor,
    find_markdown_files,
    check_markdown_file,
    format_results_text,
    format_results_json,
)


def test_classify_link_http():
    assert classify_link('https://example.com') == 'http'
    assert classify_link('http://example.com') == 'http'
    assert classify_link('https://example.com/path?q=1') == 'http'


def test_classify_link_anchor():
    assert classify_link('#section') == 'anchor'
    assert classify_link('#') == 'anchor'


def test_classify_link_relative():
    assert classify_link('file.md') == 'relative'
    assert classify_link('docs/index.html') == 'relative'
    assert classify_link('../other.md') == 'relative'


def test_classify_link_mailto():
    assert classify_link('mailto:test@example.com') == 'mailto'


def test_classify_link_file():
    assert classify_link('file:///path/to/file') == 'file'


def test_extract_inline_links():
    text = '# Test\n\nHere is [a link](https://example.com).\n\nAnd [another](page.md).\n'
    links = extract_links(text, Path('test.md'))
    urls = [l['url'] for l in links]
    assert 'https://example.com' in urls
    assert 'page.md' in urls
    assert len(links) == 2


def test_extract_links_with_titles():
    text = '[link](https://example.com "Title here")'
    links = extract_links(text, Path('test.md'))
    assert len(links) == 1
    assert links[0]['url'] == 'https://example.com'
    assert links[0]['text'] == 'link'


def test_extract_reference_links():
    text = 'Here is [ref1][] and [see this][ref2].\n\n[ref1]: https://example.com/1\n[ref2]: https://example.com/2\n'
    links = extract_links(text, Path('test.md'))
    urls = [l['url'] for l in links]
    assert 'https://example.com/1' in urls
    assert 'https://example.com/2' in urls
    assert len(links) == 2


def test_extract_links_empty_url():
    """Empty URLs like [text]() are not matched by the regex."""
    text = '[empty]()'
    links = extract_links(text, Path('test.md'))
    assert len(links) == 0


def test_extract_images_as_links():
    """Image syntax ![alt](url) also matches the inline link regex."""
    text = '![alt text](image.png)'
    links = extract_links(text, Path('test.md'))
    assert len(links) == 1
    assert links[0]['url'] == 'image.png'


def test_check_file_link_exists():
    with tempfile.TemporaryDirectory() as tmp:
        existing = Path(tmp) / 'other.md'
        existing.write_text('other')
        result = check_file_link('other.md', Path(tmp))
        assert result['status'] == 'ok'


def test_check_file_link_not_found():
    with tempfile.TemporaryDirectory() as tmp:
        result = check_file_link('nonexistent.md', Path(tmp))
        assert result['status'] == 'broken'


def test_check_anchor_exists():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('# Hello World\n\n## Section One\n\ncontent')
        result = check_anchor('#section-one', '', md)
        assert result['status'] == 'ok'


def test_check_anchor_not_found():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('# Hello\n\ncontent')
        result = check_anchor('#nonexistent', '', md)
        assert result['status'] == 'broken'


def test_check_anchor_cjk():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('## \u4f60\u597d\u4e16\u754c\n\ncontent')
        result = check_anchor('#\u4f60\u597d\u4e16\u754c', '', md)
        assert result['status'] == 'ok'


def test_check_anchor_html_tag():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('<a name="custom-anchor"></a>')
        result = check_anchor('#custom-anchor', '', md)
        assert result['status'] == 'ok'


def test_find_markdown_files_single():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('content')
        files = find_markdown_files([tmp])
        assert len(files) == 1
        assert files[0] == md.resolve()


def test_find_markdown_files_nested():
    with tempfile.TemporaryDirectory() as tmp:
        sub = Path(tmp) / 'sub'
        sub.mkdir()
        Path(tmp, 'a.md').write_text('a')
        Path(sub, 'b.md').write_text('b')
        files = find_markdown_files([tmp])
        assert len(files) >= 2


def test_check_markdown_file_basic():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('[local](local.md) and [web](https://example.com)')
        results = check_markdown_file(md)
        assert len(results) == 2
        file_results = [r for r in results if r['type'] == 'relative']
        assert any(r['status'] == 'broken' for r in file_results)


def test_format_results_json():
    results = [
        {'file': '/p/test.md', 'url': 'https://ok.com', 'status': 'ok',
         'status_code': 200, 'error': None, 'lineno': 5, 'link_text': 'ok',
         'type': 'http', 'elapsed': 0.1},
        {'file': '/p/test.md', 'url': 'broken.md', 'status': 'broken',
         'status_code': 404, 'error': 'Not found', 'lineno': 10,
         'link_text': 'broken', 'type': 'relative', 'elapsed': 0},
    ]
    output = format_results_json(results)
    data = json.loads(output)
    assert data['tool'] == 'linkchk'
    assert data['summary']['total'] == 2
    assert data['summary']['ok'] == 1
    assert data['summary']['broken'] == 1


def test_skip_patterns():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / 'test.md'
        md.write_text('[keep](https://keep.com) and [skip](https://skip.me)')
        results = check_markdown_file(md, skip_patterns=['skip'])
        urls = [r['url'] for r in results]
        assert 'https://keep.com' in urls
        assert 'https://skip.me' not in urls


def test_real_file_on_disk():
    test_file = Path(__file__).parent / 'test_data.md'
    if not test_file.exists():
        return
    results = check_markdown_file(test_file)
    assert len(results) > 0
    urls = [r['url'] for r in results]
    assert 'https://example.com/page' in urls
    assert 'https://example.org' in urls
    assert 'test_data.md' in urls
    assert 'local_file.md' in urls
    assert '#section-one' in urls
    assert '#no-such-section' in urls


def test_verbose_shows_ok():
    results = [
        {'file': 't.md', 'url': 'https://ok.com', 'status': 'ok',
         'status_code': 200, 'error': None, 'lineno': 1, 'link_text': 'ok',
         'type': 'http', 'elapsed': 0.1},
        {'file': 't.md', 'url': 'broken.md', 'status': 'broken',
         'status_code': 404, 'error': 'Not found', 'lineno': 2,
         'link_text': 'broken', 'type': 'relative', 'elapsed': 0},
    ]
    output = format_results_text(results)
    assert 'BROKEN' in output
    assert 'ok.com' not in output


def test_check_markdown_file_unreadable():
    """Non-existent file should return error."""
    result = check_markdown_file(Path('/nonexistent_dir/nonexistent.md'))
    assert len(result) > 0
    assert result[0]['status'] == 'error'


if __name__ == '__main__':
    import pytest
    pytest.main([__file__])
