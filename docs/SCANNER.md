# Android storage scanner

## Authorize a source

Use an owned test phone or one whose owner authorized access. Approve the correct computer on the unlocked phone. Run `wa-recoverx devices` and `wa-recoverx roots --serial SERIAL`. The second command probes candidate directories and queries `sm list-volumes public` for mounted volume identifiers. It does **not** list the files on those volumes. Some vendors omit or restrict this information.

The eight [default candidates](../README.md#permission-aware-android-scanning) cover Messenger and Business, both package-level Android media folders and legacy folders, under `/sdcard` and `/storage/emulated/0`. The `--business` switch restricts candidates to the Business roots; independent export directories are not included in this mode.

`--approve-root` adds an exact directory for **this scan**. It is additive, not a replacement for the default candidates. Supply it again for each new scan, including incremental scans. The index retains the original approval scope for preview and selective export of indexed files. Android must still grant access. Do not grant a directory that contains unrelated data.

- Removable volumes: `/storage/XXXX-XXXX` or a full UUID, followed by a standard WhatsApp tree or a subfolder within it, e.g. `/storage/1234-ABCD/Android/media/com.whatsapp.w4b/WhatsApp Business/Media`. The volume root itself is never scanned.
- Exports on internal or removable storage: dedicated subdirectories under `Download`, `Downloads`, `Documents`, `Exports` or `Backups`, or dedicated top-level names such as `WhatsApp Exports`, `WhatsApp Business Backups`, `Exported Chats`, `Backups` and `Exports`. Use a mounted path or `--folder` for other locally authorized sources. No automatic whole-storage search is performed.
- `--folder` scans a **computer** directory, not an arbitrary Android path. Do not combine it with Android grants. The example [configuration](../config/scan.json) cannot grant access to roots or select a device.

In the desktop app select **Devices & access** → device, then **New scan**. Leave the computer folder empty, enter any additional device directories one per line and confirm access. **Check device roots & SD volumes** is a non-recursive probe. The **Start scan** button repeats the checks. Use **Pause**, **Resume** and **Cancel** during the scan. These are cooperative, not persistent checkpoints. Pending ADB processes can delay cancellation. The progress bar counts candidates processed, including ones rejected by metadata filters; the result count counts indexed files.

## Scope, permissions and transport

The root policy in `core/roots.py` rejects traversal, empty path components, private app storage, unsupported mounts and prefix lookalikes. `core/adb_manager.py` uses a subprocess argument vector on the host and POSIX quoting on Android. Remote reads check the canonical path using `realpath`, accepting only the expected path or the corresponding internal mount spelling. A directory must be visible, readable and searchable. The recursive `find` is limited to regular files on the same filesystem and does not follow symlinks. NUL-separated paths retain spaces, quotes, Unicode and newlines. Invalid UTF-8 paths and out-of-root entries mark the listing partial, not successful. Missing shell utilities or unsupported Android versions may prevent scanning; use the authorized folder workflow instead.

Equivalent internal paths are deduplicated **before** hashing. An unreadable first alias does not prevent trying its counterpart. Nested approved roots covered by a complete listing are skipped. Deduplication is case-sensitive and preserves the first accessible source spelling. Removable paths retain `storage/<volume-id>/` in the export. Files at different paths with identical content remain individually selectable.

| Root state | Interpretation |
|---|---|
| `accessible` | Passed the probe; during a scan, the listing also completed. |
| `alias` | Covered by a successfully enumerated equivalent or parent root. |
| `missing` | No visible directory at this path. Scoped storage may hide a directory. |
| `denied` | Read, traversal or canonical identity check failed. |
| `partial` | Some entries could not be enumerated or validated. |
| `unavailable` | Device, directory or shell command unavailable. |

No usable roots produces **No accessible roots**, not evidence of deleted files. The CLI returns an error but retains a scan report. Partial or inaccessible reads appear as **Complete with errors**; file rows with `Unreadable` have no digest. If metadata cannot be read, an inaccessible row can appear even when a size/date filter was requested. Missing sizes on such rows are represented by zero, not evidence of an empty file.

The engine checks size and second-resolution modification time before and after each ADB copy and periodically checks the selected serial during long reads. A failed transport operation is retried once from the beginning after waiting for the **same** authorized serial (`--reconnect-seconds 10` by default, range 0–120; zero means no waiting). It never selects a different phone or reauthorizes a revoked connection. ADB commands themselves have separate timeouts. After a longer disconnect, reconnect and launch a new scan. Repeating folder extraction skips verified completed files. The tool does not resume partial bytes.

## Filters and index

```sh
wa-recoverx scan --serial SERIAL --config config/scan.json --extensions jpg,mp4,crypt15 --min-bytes 1 --workers 2
wa-recoverx scans
wa-recoverx search --scan 3 --evidence 'Private'
wa-recoverx search --scan 3 --evidence 'Exported conversations'
wa-recoverx recover --scan 3 --ids 42,73 --output ./selected
wa-recoverx scan-report --scan 3 --output ./scan-3.pdf
```

Replace the example IDs with actual values from `scans` and `search`. JSON configuration keys are `extensions` (comma-separated final suffixes, case insensitive), `from_date` and `to_date` (inclusive computer-local calendar dates, YYYY-MM-DD), `min_bytes` and `max_bytes` (inclusive; null maximum means unlimited) and `reconnect_seconds`. Explicit CLI arguments override the JSON settings. Filters use file modification time, not the backup date in the filename. Name and metadata filters run before staging file contents. GUI fields use the same filter class.

`--incremental` looks up the latest completed index for the same local root or device serial, then considers only paths found again in the current approved scan. A size/mtime match reuses the prior result without transferring the file. `Cached` and `from_scan` identify reused results. Timestamps can be stale; use Full or Deep to recompute all SHA-256 values. The index is not a snapshot: simultaneous source changes can invalidate results. Export verifies new copies against the indexed hash and never overwrites an existing conflict.

## Reading evidence

Use `scan-report --output NAME.json` (or `.csv`, `.html`, `.pdf`) for the complete selected inventory, including root records, scan settings, timestamps, size, MIME, hashes, status, evidence labels and flags. `report` is separate and lists recovery history. Reports are private plaintext. Prefer JSON for lossless Unicode paths. SQLite creates new scope, access and cache tables alongside prior indexes; older records lack historical root diagnostics.

- `Existing media`, `Existing backups` and `Existing files` describe readable bytes. `Sent`, `Private`, `Status`, `Thumbnail`, `Business`, `Hidden`, `Legacy` and `Removable` are path-based clues. `Private` means a directory **inside the approved shared tree**, never a private application sandbox.
- `Encrypted backups` indicates a `.crypt*` filename, with the suffix in `backup_version`. `backup_date` is a valid YYYY-MM-DD date found in the backup filename, not a verified creation date. The scanner never decrypts the payload.
- `Exported conversations` is a heuristic: a recognized numeric message header among the first ten lines of a bounded sample from TXT or a ZIP with one supported TXT member. Chat content is not stored in the index. Use `import-chat` for parsing and review.
- `Duplicate files` are nonempty records sharing SHA-256. `Surviving media copies` marks media members of those groups. Neither label establishes which copy came first, who sent it, or whether any other copy was deleted.
- `Corrupted files (suspected)` means validation failed or the codec is unsupported. `Empty files` means a readable zero-length file. `Inaccessible files` means the read/inspection could not complete. Signature checks and MIME inference are not proof of playability. The tool never reports a deleted-file recovery based only on the existence of a file.
