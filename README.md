<a name="top"></a>

<div align="center">

<h1><img src="assets/readme-banner.svg" width="100%" alt="WA-RecoverX — Offline WhatsApp recovery and backup analysis for Android"></h1>

[![Verify and package](https://github.com/mrdineshpathro/WhatsRecover-X/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/mrdineshpathro/WhatsRecover-X/actions/workflows/verify.yml)
[![Preview v1.1.0](https://img.shields.io/badge/preview-v1.1.0-42edac?style=flat-square)](https://github.com/mrdineshpathro/WhatsRecover-X/releases/tag/v1.1.0)
[![Python 3.10 or newer](https://img.shields.io/badge/Python-3.10%2B-449bff?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![MIT license](https://img.shields.io/badge/license-MIT-42edac?style=flat-square)](LICENSE)

**Find surviving files. Compare backups. Verify every copy.**

[🚀 Install](#install) · [📱 First recovery](#first-recovery) · [🔎 Scanner](#permission-aware-android-scanning) · [⌨️ CLI](#cli) · [💬 Chats](#chats) · [🛟 Help](#help)

</div>

WA-RecoverX helps you find and copy **WhatsApp Messenger and Business** files from your Android phone, mounted storage or computer. Use the desktop app to preview a selection, or the CLI to compare two backups. After installation, the core works offline without a subscription, telemetry or cloud uploads.

> [!IMPORTANT]
> **Recovery means copying files that still exist and are readable.** A thumbnail may be all that remains. WA-RecoverX cannot restore permanently erased data, bypass Android permissions or decrypt protected WhatsApp databases. Use only devices and folders you’re authorized to access.

## 🧭 What do you want to do?

| Your goal | Start here |
| :--- | :--- |
| 📷 Find a photo or voice note | [Scan a folder or phone](#first-recovery), filter the results and preview a file. |
| 🗂️ Check what changed between backups | [Compare two scans](#compare) by content, even if filenames changed. |
| 💬 Search an exported conversation | [Open a TXT or ZIP chat](#chats) and filter by sender or phrase. |
| 🔐 Make a private backup | [Export a selection](#export) or create a password-protected ZIP. |
| 📊 Document what you found | [Choose a report](#reports) for the inventory or the actual transfers. |

**🧪 Preview release:** [v1.1.0](https://github.com/mrdineshpathro/WhatsRecover-X/releases/tag/v1.1.0) includes the permission-aware scanner. Physical Android device validation is still pending. Read the [verification notes](docs/VERIFICATION.md) before relying on it for important data. This independent project is not affiliated with WhatsApp or Meta.

<a name="install"></a>

## 🚀 Install

Use Python **3.10+**, a trusted desktop account and a private local disk. The installers download dependencies with your approval and use a virtual environment. On Kali, leave the system Python untouched.

### 🐧 Linux · Kali, Debian, Ubuntu & Arch

```sh
git clone https://github.com/mrdineshpathro/WhatsRecover-X.git
cd WhatsRecover-X
chmod +x install.sh
./install.sh
export PATH="$HOME/.local/bin:$PATH"
wa-recoverx doctor
wa-recoverx gui
```

### 🪟 Windows 10 & 11

Use PowerShell with the Windows Python launcher installed.

```powershell
git clone https://github.com/mrdineshpathro/WhatsRecover-X.git
cd WhatsRecover-X
powershell -ExecutionPolicy Bypass -File .\install.ps1
# Open a new terminal:
wa-recoverx doctor
wa-recoverx gui
```

<details>
<summary><strong>🧰 CLI-only installation, environment paths and optional tools</strong></summary>

The installers use `~/.local/share/wa-recoverx/venv` or `%LOCALAPPDATA%\WA-RecoverX\venv`. For **CLI only**, create and activate a Python virtual environment and run `python -m pip install .` from the checkout. Use `python -m pip install ".[gui]"` to include PySide6.

| Tool | Needed for |
|---|---|
| Android Platform Tools (`adb`) | Authorized device access, not local folders |
| PySide6 + native Qt libraries | Desktop, PDF and codec-dependent playback |
| FFmpeg and FFprobe | Deep AV metadata, audio conversion and video remux |
| Tesseract with English data | Optional local OCR |
| Trusted offline Ollama with preinstalled model | Optional assistant only |
| Android 8+ | Optional [SAF companion](docs/BUILD.md#android-companion) |

</details>

<a name="first-recovery"></a>

## 📱 Your first recovery

**Already have a backup folder?** You can try the scanner without a phone, USB debugging or ADB. Replace `./phone-copy` with your folder. These commands create a local index and a report, not a second copy of your media.

```sh
wa-recoverx scan --folder ./phone-copy
wa-recoverx search --type images
wa-recoverx scan-report --output inventory.html
```

### 🖥️ Desktop walkthrough

1. **Choose a source** in `wa-recoverx gui`.
   - **Folder:** Open **New scan** and select a local backup or mounted MTP folder. Windows Explorer’s virtual phone storage isn’t a filesystem path. Copy the folder to your PC first or use ADB.
   - **Phone:** Unlock it, connect a USB data cable and enable USB debugging in Developer options. Verify the computer’s RSA fingerprint before approving it. Select its serial in **Devices & access** and leave the computer folder blank.
2. **Scan.** Confirm authorization and start **Full** or **Deep**. Keep the phone connected and unlocked. ADB stages one file per worker on your computer, so use one worker for very large videos.
3. **Preview.** Open **Recovery results**. Filter by path, type, size or date. Double-click a row for metadata and supported previews.
4. **Copy.** Use Ctrl/Shift or **All**, then **Recover selection**. Choose an empty folder **outside the source**. For ZIP exports, a blank passphrase means no encryption.
5. **Verify.** Check **History & reports** for `Verified`, `Already verified` or `Failed`. Keep the originals until you’ve checked the copies. Revoke debugging access when finished.

<a name="permission-aware-android-scanning"></a>

## 🔎 Permission-aware Android scanning

Run `wa-recoverx roots` to see directory access and public volume IDs. The scanner checks each path below under both **`/sdcard/`** and **`/storage/emulated/0/`**, then skips equivalent locations.

| App | Android media folder | Legacy folder |
| :--- | :--- | :--- |
| Messenger | `Android/media/com.whatsapp/` | `WhatsApp/` |
| Business | `Android/media/com.whatsapp.w4b/` | `WhatsApp Business/` |

> [!TIP]
> **No results?** Check **Root access** before assuming anything was deleted. A missing folder may be hidden by Android, and a partial scan can omit unreadable files.

<details>
<summary><strong>💾 Approve an SD card or export folder and filter a scan</strong></summary>

To add a removable card or a dedicated export folder, use **New scan → Additional approved Android directories** (one absolute path per line) or repeat `--approve-root`. Use the actual volume ID from your device, not the example below. Permission to scan a directory includes its hidden and nested files. Do not approve a mixed-use folder.

```sh
wa-recoverx roots --serial SERIAL
wa-recoverx scan --serial SERIAL --approve-root '/storage/1234-ABCD/WhatsApp' \
  --approve-root '/sdcard/Download/Chat exports'
wa-recoverx scan --serial SERIAL --extensions jpg,png,webp \
  --from-date 2025-01-01 --to-date 2025-12-31 \
  --min-bytes 1024 --max-bytes 5000000
wa-recoverx scan --serial SERIAL --incremental --config config/scan.json
wa-recoverx search --evidence 'Status'
wa-recoverx scan-report --output inventory.json
```

**Root access** and **Scan report** in Recovery results use the selected scan, not the recovery history. See [scanner guide](docs/SCANNER.md) for approval rules, filtering, retry behavior, classifications and limitations. The app never asks for your WhatsApp account password, PIN, OTP, private keys or Google credentials.

</details>

### 🎛️ Pick a scan mode

| Mode | When to use it |
| :--- | :--- |
| **Full** · default | Inventory regular files recursively, including hidden folders and surviving thumbnails. |
| `--quick` | Skip unknown categories while still hashing matching files. |
| `--deep` | Decode supported images, collect selected EXIF fields and visual hashes, and probe audio/video with FFprobe. |
| `--media` | Focus on media, including voice notes, stickers and thumbnails. |
| `--backups` | Look for archives and database backups. |
| `--incremental` | Reuse prior results for the same folder or device when path, size and modification time match. |

Choose one mode per scan. `--business` restricts Android roots and can accompany a mode. Incremental results show `Cached` and the originating scan ID. Run Full or Deep when you need fresh hashes.

<a name="cli"></a>

## ⌨️ CLI cookbook

Run `wa-recoverx --help` to browse commands. Replace `SERIAL`, host addresses and example IDs with your own values. Commands default to the newest scan; use `--scan N` where supported. Running a scan authorizes the app to read that source.

### 🔌 Connect and inspect

```sh
wa-recoverx devices
wa-recoverx device-info --serial SERIAL
wa-recoverx roots --serial SERIAL
wa-recoverx scan --serial SERIAL --business --media
```

<details>
<summary><strong>📡 Wireless debugging on a trusted local network</strong></summary>

Use the two ports shown by Android. Enter the pairing code directly into ADB when prompted.

```sh
wa-recoverx connect --address HOST:PAIRING_PORT --pair
wa-recoverx connect --address HOST:DEBUG_PORT
```

</details>

<a name="compare"></a>

### 🗂️ Find duplicates and compare backups

```sh
wa-recoverx scan --folder ./phone-copy --deep --workers 2
wa-recoverx scans
wa-recoverx search 'Sent/' --type images
wa-recoverx search --damaged
wa-recoverx find-files 'Find all PDF files from last month'
wa-recoverx backups
wa-recoverx duplicates
wa-recoverx duplicates --similar
wa-recoverx compare --old 1 --new 2 --backups
```

- **Exact duplicates** are nonempty files with matching SHA-256 hashes. `--similar` groups matching 8×8 visual hashes from Deep scans. Check those matches by eye.
- **Older-only results** have no identical hash in the newer scan. Check scope and unreadable files before drawing conclusions. Omit `--backups` to compare all categories.
- **Path labels** such as `Sent` or `Private` describe folders, not proof of who sent a file. `find-files` recognizes a limited set of English type, screenshot and date phrases. Use `search` for path substrings.

<a name="export"></a>

### 🔐 Export and verify

Use the file IDs shown by `search`. These examples are alternatives:

```sh
wa-recoverx recover --ids 3,5 --output ./selected
wa-recoverx recover --type images --output ./photos
wa-recoverx recover --all --output ./snapshot.zip --encrypt
wa-recoverx import-archive ./snapshot.zip --output ./unpacked --encrypted
```

New copies are verified with SHA-256. Re-run a folder export after interruption to verify and skip completed files. Conflicts are never overwritten. Use a new destination for changed files. Resume works per file, not by byte offset. Add `--organize` to group by category instead of retaining relative paths.

<details>
<summary><strong>🖼️ Which formats can I copy or preview?</strong></summary>

JPEG, PNG, WebP, GIF, HEIC, AVIF, MP4, MOV, MKV, OPUS, OGG, MP3, M4A, PDF, Office files, text, ZIP, CRYPT variants and other regular files can be copied. Extension, path and signature checks are heuristic. Some formats are copy/metadata only. Empty, damaged and unreadable are distinct. An export can be byte-perfect but still corrupt.

</details>

<a name="reports"></a>

### 📊 Inventory or recovery report?

| Question | Command | Scope |
| :--- | :--- | :--- |
| What was visible? | `wa-recoverx scan-report --output inventory.json` | One scan, including root access, filters and evidence labels. |
| What was copied? | `wa-recoverx report --output review.html` | All local recovery history, including failures, paths, hashes and UTC export times. |

Choose HTML, JSON, CSV or PDF for scan reports. Recovery history also supports TXT and XLSX. For example, `wa-recoverx report --format pdf` creates a PDF. Modification times are Unix seconds. Use JSON or HTML for multilingual text.

> [!WARNING]
> Reports and the local index are **not encrypted**, even when the media ZIP is encrypted. Store them privately. Never share a real report in a public issue.

<a name="chats"></a>

## 💬 Chats and backup archives

```sh
wa-recoverx import-chat ./chat.zip --text payment --output matches.html
wa-recoverx import-chat ./old.txt --newer ./new.txt --output older-only.json
wa-recoverx import-chat ./chat.txt --sender Ana --output ana.csv
wa-recoverx import-archive ./companion.zip --output ./restored
```

Common numeric Android/iOS UTF-8 TXT headers, emoji and multiline messages are supported. The parser preserves source order and date strings instead of guessing day/month order. Single-TXT chat ZIPs are read without extraction (32 MiB text limit); matching attachment names are noted, not executed. Older-only comparison uses exact timestamp, sender and body with occurrence counts. Locale changes and different export settings can cause differences. General ZIP import uses a new folder, rejects traversal and links, and limits entry count, size and compression ratio. Do not import unknown archives.

> [!NOTE]
> **Encrypted `.crypt*` backups:** the app identifies the suffix and indexes metadata/hashes only. Keep an unmodified copy. Use WhatsApp's official backup restore on the original account, with the required phone number, account and backup credentials. Consult [WhatsApp Help](https://faq.whatsapp.com/) before changing or reinstalling anything. No key-based database decryption is implemented.

## 🛠️ Media repair and OCR

```sh
wa-recoverx repair 3 --action thumbnail --output preview.jpg
wa-recoverx repair 3 --action image --output rebuilt.png
wa-recoverx repair 5 --action remux --output remuxed.mp4
wa-recoverx repair 7 --action audio --output voice.wav
wa-recoverx extract-text receipt.png
```

Repair creates a separate file from decodable content. Remuxing cannot reconstruct missing frames.

<details>
<summary><strong>🤖 Optional local assistant · OCR, chat summaries and semantic search</strong></summary>

```sh
wa-recoverx assistant --model LOCAL_TEXT_MODEL --chat chat.txt --question 'Summarize this conversation'
wa-recoverx assistant --model LOCAL_EMBED_MODEL --chat chat.txt --semantic --question 'payment information'
wa-recoverx assistant --model LOCAL_VISION_MODEL --image receipt.jpg --question 'Classify and suggest a filename'
wa-recoverx assistant --model LOCAL_TEXT_MODEL --question 'Summarize recovery outcomes'
```

The assistant is off until invoked. Use a trusted offline Ollama daemon on loopback with cloud functionality disabled. No automatic downloads. Text prompts use at most 4,500 context characters; semantic ranking embeds batches of 16 messages (first 2,000 characters each). Vision sends a resized image locally. AI output is advisory, never an inventory or proof of recovery. See [security boundaries](SECURITY.md).

</details>

## 🧩 How it works

```mermaid
flowchart LR
  Android[Authorized Android] -->|ADB| Scanner
  Android -->|SAF local ZIP + manual USB copy| Folder
  Folder[Local or mounted folders] --> Scanner
  Scanner[Parallel scanner] --> SQLite[(Private local index)]
  SQLite --> UI[PySide6 or Typer]
  SQLite --> Inventory[Scan reports]
  UI --> Preview[Read-only previews]
  UI --> Export[SHA-256 verified copies]
  Export --> History[(Recovery history)] --> Reports
  UI -. explicit invocation .-> Local[OCR / local Ollama]
```

`core/` contains transport, inventory, validators, chat, archive, repair and transfer logic. `database/` owns SQLite; `cli/` and `gui/` share these operations. `ai/` and `reports/` are optional workflows. Kotlin sources are in `android_companion/`.

<a name="help"></a>

## 🛟 FAQ and troubleshooting

<details>
<summary><strong>Unauthorized, offline or missing device?</strong></summary>

Check `adb devices`, reconnect with a known data cable and accept Android's prompt. Check OEM drivers on Windows and USB/udev access on Linux. Do not run the app as root. If a device disappears, reconnect, recheck authorization and retry. The scanner retries an interrupted read once on the same authorized serial. Review partial results and re-run the scan if it remains offline.

</details>

<details>
<summary><strong>No files?</strong></summary>

A missing or restricted directory is not evidence of deletion. Check the selected profile, Business root, storage mode or a user-exported folder. MTP visibility varies by OEM.

</details>

<details>
<summary><strong>Qt fails to load?</strong></summary>

Run `wa-recoverx doctor`, install system graphics/XCB libraries from `install.sh` and use a graphical session. Preview depends on Qt codecs. A missing preview does not prevent a verified copy.

</details>

<details>
<summary><strong>Remove local data?</strong></summary>

Close the GUI and run `wa-recoverx purge`. This removes the SQLite index/history, not exports, reports or originals. See [SECURITY.md](SECURITY.md) for other artifacts. Linux uninstall: `./uninstall.sh`. On Windows remove the app venv and its user PATH entry.

</details>

## 🤝 Contribute

[Build packages](docs/BUILD.md) · [Check validation status](docs/VERIFICATION.md) · [Read the changelog](CHANGELOG.md) · [Report a security issue](SECURITY.md)

Use synthetic fixtures and regression tests, keep source files read-only and describe platform limitations. Never attach real chats, serial numbers or credentials to issues. Run `ruff check .` and `python -m pytest` before submitting changes.

---

<div align="center">

**Built by [Dinesh Pathro](https://github.com/mrdineshpathro)**

[📸 Instagram](https://www.instagram.com/mr_dineshpatro) · [☕ Support the project](https://buymeacoffee.com/mrdineshpathro) · [📄 MIT License](LICENSE) · [⬆️ Back to top](#top)

</div>
