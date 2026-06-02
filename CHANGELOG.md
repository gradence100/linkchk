# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

### Changed

### Deprecated

### Removed

### Fixed

### Security

## [0.1.0] - 2025-06-02

### Added

- Link extraction: inline, reference-style, and shortcut markdown links
- HTTP checking: HEAD requests to external URLs, reports status codes
- File checking: verify relative file references exist on disk
- Anchor checking: match `#section` links against headings (including CJK)
  and `<a name="...">` / `<a id="...">` tags
- Skip patterns: exclude URLs containing certain strings (`--skip`)
- JSON output: machine-readable format for toolchain integration (`--json`)
- Recursive directory scanning (`--all`)
- pyproject.toml for pip installation
- MIT LICENSE
- README with usage examples and exit code documentation
- 24 unit tests
