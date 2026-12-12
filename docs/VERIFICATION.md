# Verification and release gates

Development snapshot 1.0.0, 2026-12-12. This is not a claim of production readiness.

## Local results

Debian 12 x86-64 sandbox, Python 3.11.2. All media and messages were synthesized for tests. No phones, private backups or accounts were used.

| Check | Result |
|---|---|
| `python -m pytest -q -rs` with FFmpeg/FFprobe on PATH | 32 passed, 1 skipped (Qt import: missing `libGL.so.1`) |
| `ruff check .` / `ruff format --check .` | Passed |
| `python -m pip check` | Passed |
| `bash -n` on install, uninstall and packaging scripts | Passed syntax checks, not installed system-wide |
| `python -m build` | Wheel and sdist built |

The FFmpeg test ran with binaries from the `ffmpeg-binaries` Python package on PATH. It creates a short MPEG-4 test pattern and sine tone, probes metadata, remuxes and converts to WAV. Other checks include mocked ADB listing, quoting, unauthorized/offline devices and short transfers; access errors; hashing, mismatch rejection, folder restart, 1,006-file inventory, incremental reuse, image validation, cancellation, traversal, unsafe links, ZIP/AES round-trips, chat comparisons, all six report writers, CLI integration, local date rules, and mocked OCR/model/embedding responses. Test skipping when codecs are unavailable is reported by `-rs`. GUI imports are required in the configured CI environment. No GitHub Actions result is claimed.

## Scanner upgrade verification (1.1.0)

The updated suite had **60 passed and 1 skipped** (PySide6 unavailable in this environment). Ruff checks, dependency checks, wheel and source builds passed. An installed-wheel CLI smoke test confirmed that a filtered scan, incremental rescan, JSON report and selective verified export retained a `.Statuses` subfolder. The scanner update was tested separately with synthetic storage, a temporary POSIX fake ADB executable, real local shell commands and mocked device states. Tests cover mount alias deduplication, denied and partial roots, selective SD grants, exact paths including quotes and newlines, symlink rejection, cached ADB records, metadata filters, chat detection, pause/resume, disconnection, report formats and verified extraction. See [scanner guide](SCANNER.md). This does not validate the remote shell on a physical Android device. Run `python -m pytest -q -rs` to see which optional integration tests ran on your machine.

## What is not yet verified or implemented

- No physical-device testing, wireless pairing, actual MTP mount, USB transfer, Windows host, native desktop interaction, Android SDK build, release signing, or real Tesseract/Ollama run here. Qt packages installed but native GL/EGL, XKB and D-Bus libraries are absent. No fabricated screenshots. Test on real target systems before a release. The EXE, DEB, AppImage and APK are build configurations, not verified binaries.
- GUI functions are grouped into a workspace and preview dialogs, not twenty standalone screens. No custom transition animations. Chat export/comparison, archive import, semantic ranking, vision prompts, wireless pairing and some advanced filtering are CLI workflows. PDF and playback depend on host codecs/fonts. Office files have metadata, not rendered previews. Image previews are bounded; GIFs show a still. Some previews parse on the UI thread.
- MTP requires an OS-mounted path or a manual copy. No direct Windows WPD backend. ADB can retry one read on the same authorized serial, not restart a whole job. A blocked OS/device read may delay cancellation. Pause/resume is cooperative during scans/transfers only, not a persistent scan checkpoint. Unfinished ZIPs and partial individual transfers must restart. File lists, database snapshots, reports and chat records use memory proportional to collection size; content hashing/copy uses chunks. Very large collections have not been benchmarked.
- The companion scans visible local SAF trees and creates a local ZIP for manual USB transfer. It has last-export metadata, not a USB connection history, direct secure desktop bridge or encrypted device-side export. Android can hide files from the provider. A count is never evidence of complete access.
- Recovery is surviving-file extraction, not deleted-block recovery. No encrypted database decryption, even with keys. No embedded thumbnail carving, reconstruction of missing frames, exhaustive corruption detection or evidentiary chain of custody. Scan modes and exact/visual comparisons do not establish past deletion. Export history tracks recovery attempts, not every derivative, user cancellation or failed setup.
- NLP shortcuts recognize a few type/date patterns, not arbitrary queries. No persistent cross-library OCR index, automatic bulk classifier, GPU scheduler or autonomous file changes. Optional local model answers need human review. OCR defaults to Tesseract's default language. Chat headers, attachment markers and aliases vary across locales. PDF output has limited Unicode support. HTML and JSON are preferable for multilingual data.

## Manual acceptance checklist

1. On each desktop target install into a fresh user profile, run `doctor`, launch both themes and test keyboard selection, previews and device switching.
2. With a spare test phone, deny USB first, then approve the correct RSA fingerprint. Check manufacturer, model, battery, storage and package listings. Repeat with a second serial and a Business installation. Compare a known synthetic tree against independent SHA-256 sums.
3. Unplug mid-transfer, reconnect, retry without overwriting conflicts and inspect history. Repeat with low disk space, unusual Unicode names and a multi-gigabyte video. Verify all source hashes before/after.
4. Build the companion, deny and grant a local folder, test cancellation, manual ZIP transfer and release of persisted grants. Confirm no background operation or Internet permission.
5. Run offline, inspect network activity, review local files and permissions, and test encrypted archives in a separate AES-aware reader. Validate packaging, updater-free startup, dependency licensing and uninstall behavior before publishing.
