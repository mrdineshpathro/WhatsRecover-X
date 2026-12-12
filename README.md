<div align="center">

<img src="assets/wa-recoverx.svg" alt="WA-RecoverX logo" width="96">

# WA-RecoverX

**Advanced WhatsApp Recovery & Backup Analysis Toolkit**

`1.1.0` · `Python 3.10+` · `MIT` · `Authorized devices only`

[Install](#install) · [First recovery](#first-recovery) · [CLI](#cli) · [Build](docs/BUILD.md) · [Security](SECURITY.md)

</div>

WA-RecoverX indexes accessible WhatsApp Messenger and Business files on your Android device, mounted storage or computer. Find an older copy of a photo, compare two exports, preview a chat or make a verified copy without modifying the source. No subscription, telemetry, cloud storage or paid service. After installation, the core works offline.

**Release status:** working Python recovery core and CLI, desktop and companion source included. Not a certified forensic imager or a production-validated release. See [verification and remaining work](docs/VERIFICATION.md) before using real data. Independent project, not affiliated with WhatsApp or Meta.

> **What “recovery” means:** copying bytes that still exist and are readable. A thumbnail may be all that remains. A matching hash proves matching content, not that a file was deleted. Android encryption, sandboxing, scoped storage, flash TRIM and wear levelling prevent a shared-storage scanner from recovering permanently erased data. There is no root, permission bypass, private database extraction or CRYPT decryption here.

## Install

Use a trusted desktop account, a private local disk and an up-to-date Python. Installation downloads dependencies. Never install packages into Kali's system Python with `--break-system-packages`.

**Linux** (Kali, Debian, Ubuntu and Arch targets):

```sh
git clone https://github.com/mrdineshpathro/WhatsRecover-X.git
cd WhatsRecover-X
chmod +x install.sh
./install.sh
export PATH="$HOME/.local/bin:$PATH"
wa-recoverx doctor
wa-recoverx gui
```

**Windows 10/11** (PowerShell, Python launcher required):

```powershell
git clone https://github.com/mrdineshpathro/WhatsRecover-X.git
cd WhatsRecover-X
powershell -ExecutionPolicy Bypass -File .\install.ps1
# Open a new terminal:
wa-recoverx doctor
wa-recoverx gui
```

The scripts ask before installing dependencies. They use `~/.local/share/wa-recoverx/venv` or `%LOCALAPPDATA%\WA-RecoverX\venv`. For **CLI only**, create and activate a Python virtual environment and run `python -m pip install .` from the checkout. Use `python -m pip install ".[gui]"` to include PySide6. Use the actual checkout name above; the product is named WA-RecoverX.

| Tool | Needed for |
|---|---|
| Android Platform Tools (`adb`) | Authorized device access, not local folders |
| PySide6 + native Qt libraries | Desktop, PDF and codec-dependent playback |
| FFmpeg and FFprobe | Deep AV metadata, audio conversion and video remux |
| Tesseract with English data | Optional local OCR |
| Trusted offline Ollama with preinstalled model | Optional assistant only |
| Android 8+ | Optional [SAF companion](docs/BUILD.md#android-companion) |

## First recovery

1. **Start with a copy.** In **New scan**, choose a WhatsApp folder, an SD card backup or a mounted MTP folder. On Windows, Explorer's virtual phone storage is not a filesystem path: first copy the selected folder onto the computer, or use ADB.
2. **Alternatively connect your phone.** Unlock it, use a data-capable USB cable, enable USB debugging in Developer options, verify the computer's RSA fingerprint and approve it on the phone. Select the authorized serial in **Devices & access** and leave the folder blank. Never approve an unfamiliar computer.
3. Confirm access and start **Full** or **Deep**. The scan reads all eligible files, not just names. ADB temporarily stages one file per worker on the host. Use one worker for very large videos. Keep the phone connected and unlocked.
4. Open **Recovery results**. Filter by path, type, minimum bytes or modified date. Double-click a row for metadata and supported previews. Use Ctrl/Shift or **All** to select. Choose **Recover selection** and an empty folder **outside the source**. ZIP can use a new passphrase; blank means unencrypted.
5. Check **History & reports** for `Verified`, `Already verified` or `Failed`. Keep the original until you independently confirm the copies. Disable debugging or revoke the computer's authorization when finished.

### Permission-aware Android scanning

`wa-recoverx roots` shows which standard directories are visible and readable, plus public volume IDs where Android exposes them. The scanner probes both internal mount names and deduplicates equivalent locations. By default only the following shared-storage trees are eligible:

```text
/sdcard/Android/media/com.whatsapp/             /storage/emulated/0/Android/media/com.whatsapp/
/sdcard/Android/media/com.whatsapp.w4b/         /storage/emulated/0/Android/media/com.whatsapp.w4b/
/sdcard/WhatsApp/                               /storage/emulated/0/WhatsApp/
/sdcard/WhatsApp Business/                      /storage/emulated/0/WhatsApp Business/
```

To add a removable card or a dedicated export folder, use **New scan → Additional approved Android directories** (one absolute path per line) or repeat `--approve-root`. Use the actual volume ID from your device, not the example below. Permission to scan a directory includes its hidden and nested files. Do not approve a mixed-use folder.

```sh
wa-recoverx roots --serial SERIAL
wa-recoverx scan --serial SERIAL --approve-root '/storage/1234-ABCD/WhatsApp' --approve-root '/sdcard/Download/Chat exports'
wa-recoverx scan --serial SERIAL --extensions jpg,png,webp --from-date 2025-01-01 --to-date 2025-12-31 --min-bytes 1024 --max-bytes 5000000
wa-recoverx scan --serial SERIAL --incremental --config config/scan.json
wa-recoverx search --evidence 'Status'
wa-recoverx scan-report --output inventory.json
```

**Root access** and **Scan report** in Recovery results use the selected scan, not the recovery history. See [scanner guide](docs/SCANNER.md) for approval rules, filtering, retry behavior, classifications and limitations. The app never asks for your WhatsApp account password, PIN, OTP, private keys or Google credentials.

## CLI

```sh
wa-recoverx --help
wa-recoverx devices
wa-recoverx device-info --serial SERIAL
wa-recoverx connect --address HOST:PAIRING_PORT --pair   # enter code into adb itself
wa-recoverx connect --address HOST:DEBUG_PORT
wa-recoverx scan --serial SERIAL --business --media
wa-recoverx scan --folder ./phone-copy --deep --workers 2
wa-recoverx scans
wa-recoverx search 'Sent/' --type images
wa-recoverx search --damaged
wa-recoverx find-files 'Find all PDF files from last month'
wa-recoverx backups
wa-recoverx duplicates
wa-recoverx duplicates --similar
wa-recoverx compare --old 1 --new 2 --backups
wa-recoverx recover --ids 3,5 --output ./selected
wa-recoverx recover --type images --output ./photos
wa-recoverx recover --all --output ./snapshot.zip --encrypt
wa-recoverx import-archive ./snapshot.zip --output ./unpacked --encrypted
wa-recoverx report --format pdf
wa-recoverx report --output ./review.html
```

Numbers are examples. Use `scans` and `search` to obtain actual scan and file IDs. Commands default to the most recent scan; use `--scan N` where available to select another. Specifying a path or running a device scan is the CLI's explicit instruction to read that source. For wireless debugging use only a trusted local network and the ports shown by Android. `adb pair` reads the code directly from your terminal.

### Scan and recovery semantics

- **Full** inventories regular files recursively, including surviving Sent, received, downloaded and thumbnail directories. Paths are evidence, not proof of who sent a file. **Quick** skips unknown categories but still hashes files. **Deep** also decodes supported images, records selected EXIF fields and a visual hash, and probes supported AV containers when FFprobe is installed. `--media`, `--backups`, `--quick`, `--deep` and `--incremental` are mutually exclusive. `--business` limits ADB roots only.
- **Incremental** reuses prior records for the same folder or ADB serial and equivalent path when size and modification time match. Cached hashes are marked with their originating scan ID. These can be stale; use a full scan for assurance. New exports verify SHA-256. Re-run folder recovery after interruption: identical completed files are verified and skipped. Conflicts are never overwritten; use a new destination for changed files. Resume is per file, not byte offsets. `--organize` groups by category rather than retaining relative paths.
- **Duplicates** groups nonempty files with equal SHA-256. `--similar` groups equal 8×8 average hashes from Deep scans; these are only leads. **Compare** returns older content with no identical hash in the newer index, not a deletion verdict. Omit `--backups` to compare all categories. Inspect unreadable files and scan scope before drawing conclusions.
- **Formats:** JPEG, PNG, WebP, GIF, HEIC, AVIF, MP4, MOV, MKV, OPUS, OGG, MP3, M4A, PDF, Office files, text, ZIP, CRYPT variants and other regular files can be copied. Extension, path and signature checks are heuristic. Some formats are copy/metadata only. Empty, damaged and unreadable are distinct. An export can be byte-perfect but still corrupt.
- **Reports** include the entire local recovery history, not just the last scan. HTML, JSON, CSV, PDF, TXT and XLSX use the output suffix. They include paths, scan/file IDs, size, metadata, hashes, status, errors and UTC export time. Modified time is Unix seconds. Reports are plaintext; store privately. For full Unicode use JSON or HTML rather than PDF's built-in font.

### Chats and backup archives

```sh
wa-recoverx import-chat ./chat.zip --text payment --output matches.html
wa-recoverx import-chat ./old.txt --newer ./new.txt --output older-only.json
wa-recoverx import-chat ./chat.txt --sender Ana --output ana.csv
wa-recoverx import-archive ./companion.zip --output ./restored
```

Common numeric Android/iOS UTF-8 TXT headers, emoji and multiline messages are supported. The parser preserves source order and date strings instead of guessing day/month order. Single-TXT chat ZIPs are read without extraction (32 MiB text limit); matching attachment names are noted, not executed. Older-only comparison uses exact timestamp, sender and body with occurrence counts. Locale changes and different export settings can cause differences. General ZIP import uses a new folder, rejects traversal and links, and limits entry count, size and compression ratio. Do not import unknown archives.

**Encrypted `.crypt*` backups:** the app identifies the suffix and indexes metadata/hashes only. Keep an unmodified copy. Use WhatsApp's official backup restore on the original account, with the required phone number, account and backup credentials. Consult [WhatsApp Help](https://faq.whatsapp.com/) before changing or reinstalling anything. No key-based database decryption is implemented.

### Repair and local assistance

```sh
wa-recoverx repair 3 --action thumbnail --output preview.jpg
wa-recoverx repair 3 --action image --output rebuilt.png
wa-recoverx repair 5 --action remux --output remuxed.mp4
wa-recoverx repair 7 --action audio --output voice.wav
wa-recoverx extract-text receipt.png
wa-recoverx assistant --model LOCAL_TEXT_MODEL --chat chat.txt --question 'Summarize this conversation'
wa-recoverx assistant --model LOCAL_EMBED_MODEL --chat chat.txt --semantic --question 'payment information'
wa-recoverx assistant --model LOCAL_VISION_MODEL --image receipt.jpg --question 'Classify and suggest a filename'
wa-recoverx assistant --model LOCAL_TEXT_MODEL --question 'Summarize recovery outcomes'
```

Repair creates separate derivatives from decodable content; remuxing cannot reconstruct missing frames. `find-files` is a limited English rule matcher for type, screenshot names and dates (today, yesterday, last month); use `search` for arbitrary path substrings. The assistant is off until invoked. Use a trusted offline Ollama daemon on loopback with cloud functionality disabled. No automatic downloads. Text prompts use at most 4,500 context characters; semantic ranking embeds batches of 16 messages (first 2,000 characters each). Vision sends a resized image locally. AI output is advisory, never an inventory or proof of recovery. See [security boundaries](SECURITY.md).

## Architecture

```mermaid
flowchart LR
  Android[Authorized Android] -->|ADB| Scanner
  Android -->|SAF local ZIP + manual USB copy| Folder
  Folder[Local or mounted folders] --> Scanner
  Scanner[Parallel scanner] --> SQLite[(Private local index)]
  SQLite --> UI[PySide6 or Typer]
  UI --> Preview[Read-only previews]
  UI --> Export[SHA-256 verified copies]
  Export --> History[(Recovery history)] --> Reports
  UI -. explicit invocation .-> Local[OCR / local Ollama]
```

`core/` contains transport, inventory, validators, chat, archive, repair and transfer logic. `database/` owns SQLite; `cli/` and `gui/` share these operations. `ai/` and `reports/` are optional workflows. Kotlin sources are in `android_companion/`.

## FAQ and troubleshooting

- **Unauthorized, offline or missing device?** Check `adb devices`, reconnect with a known data cable and accept Android's prompt. Check OEM drivers on Windows and USB/udev access on Linux. Do not run the app as root. If a device disappears, reconnect, recheck authorization and retry. The scanner retries an interrupted read once on the same authorized serial. Review partial results and re-run the scan if it remains offline.
- **No files?** A missing or restricted directory is not evidence of deletion. Check the selected profile, Business root, storage mode or a user-exported folder. MTP visibility varies by OEM.
- **Qt fails to load?** Run `wa-recoverx doctor`, install system graphics/XCB libraries from `install.sh` and use a graphical session. Preview depends on Qt codecs. A missing preview does not prevent a verified copy.
- **Remove local data?** Close the GUI and run `wa-recoverx purge`. This removes the SQLite index/history, not exports, reports or originals. See [SECURITY.md](SECURITY.md) for other artifacts. Linux uninstall: `./uninstall.sh`. On Windows remove the app venv and its user PATH entry.

## Development

See [build instructions](docs/BUILD.md), [verification](docs/VERIFICATION.md), [changelog](CHANGELOG.md) and [security policy](SECURITY.md). Contributions should include synthetic fixtures and regression tests, keep sources read-only and describe platform limitations. Never attach real chats, serials or keys to issues. Run `ruff check .` and `python -m pytest` before submitting changes.

[MIT](LICENSE) · [Dinesh Pathro](https://github.com/mrdineshpathro) · [Instagram](https://www.instagram.com/mr_dineshpatro) · [Support](https://buymeacoffee.com/mrdineshpathro)
