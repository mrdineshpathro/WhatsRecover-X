# Changelog

## 1.1.0 — scanner preview (2026-12-12)

- Probe shared WhatsApp and Business roots, deduplicate mount aliases and support explicit removable storage and export folder grants.
- Add canonical path checks, retry on the same authorized device, incremental hash provenance and date, extension and size filters.
- Expose scan classifications, root diagnostics and inventory reports through the CLI and desktop.
- See [scanner guide](docs/SCANNER.md) for usage and recovery limitations.

## 1.0.0 — development snapshot

- Initial offline scan/index, chat parsing, archive import, selective export and reports.
- Added ADB authorization checks, metadata inspection, duplicate and comparison tools, media derivatives and optional local assistant.
- Added PySide6 desktop workspace, Android SAF companion source, installers, packaging recipes and synthetic verification suite.
- Not yet validated on physical Android hardware. See docs/VERIFICATION.md for release gates.
