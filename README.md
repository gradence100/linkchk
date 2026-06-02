# linkchk — check links in markdown files

Scans markdown files, extracts all links, and checks whether they are reachable.
External HTTP(S) links get a HEAD request; internal file and anchor references
are checked against the filesystem.

Like taking a walk through the documentation and gently poking each path to
see if it still leads somewhere.

## Features

- **Link extraction**: supports inline, reference-style, and shortcut markdown links
- **HTTP checking**: sends HEAD requests to external URLs, reports status codes
- **File checking**: verifies relative file references exist on disk
- **Anchor checking**: matches `#section` links against headings (including CJK) and `<a name="...">` tags
- **Skip patterns**: exclude URLs containing certain strings (`--skip`)
- **JSON output**: machine-readable output for toolchain integration (`--json`)
- **Zero external dependencies**: pure Python 3.8+ standard library

## Usage

```bash
# Check a single file
python3 linkchk.py README.md

# Check all .md files under current directory
python3 linkchk.py --all

# Check specific files or directories
python3 linkchk.py docs/ README.md

# JSON output
python3 linkchk.py docs/ --json

# Skip URLs matching patterns
python3 linkchk.py . --skip http://localhost --skip https://example.com
```

## Output example

```
--- /path/to/docs/guide.md ---
  [BROKEN] line 42: https://old-site.com/gone
           HTTP Error 404: Not Found
  [BROKEN] line 88: ../missing-page.md
           File not found: /path/to/missing-page.md

--- Summary ---
Total links: 15
OK: 12
Broken: 2
Errors: 0
Skipped: 1
```

With `--json`:

```json
{
  "tool": "linkchk",
  "results": [...],
  "summary": {"total": 15, "ok": 12, "broken": 2, "error": 0, "skipped": 1}
}
```

## Exit codes

- `0`: All links OK (or only warnings)
- `1`: Broken links found

## Install

```bash
pip install .
# Then use as:
linkchk README.md
```

Or run directly:
```bash
python3 linkchk.py README.md
```

## Run tests

```bash
python3 -m pytest test_linkchk.py -v
```

## License

MIT
