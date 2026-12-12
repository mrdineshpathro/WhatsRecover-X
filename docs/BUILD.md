# Reproducible steps for developers

Run from the repository root. Build tools download dependencies; runtime folder recovery does not. Use a clean build machine and review third-party licenses (including Qt, FFmpeg and codecs) before distribution. No signing keys, ADB binaries or models are distributed here.

## Python / source distribution

```sh
python3 -m venv .venv
. .venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -e '.[gui,dev]'
python -m pip check
ruff check .
python -m pytest -q -rs
python -m build
```

Install the resulting `dist/*.whl` in a clean venv. The wheel is CLI-first; install the `[gui]` extra for desktop. The source archive includes Android sources and packaging recipes. Use a fresh temporary `WA_RECOVERX_HOME` for smoke tests. Native Qt dependencies are listed in `install.sh`.

## Windows EXE

On Windows x64 in that environment:

```powershell
pyinstaller --clean --noconfirm --onefile --name wa-recoverx main.py
.\dist\wa-recoverx.exe doctor
.\dist\wa-recoverx.exe gui
```

Keep a console for Typer prompts. Install platform tools, Tesseract and FFmpeg separately. Do not cross-build the EXE from Linux.

## Linux amd64

On a baseline supported Linux host with PyInstaller, `dpkg-deb` and (for AppImage) a verified `appimagetool` on PATH:

```sh
packaging-linux/build.sh deb
packaging-linux/build.sh appimage
```

Artifacts are under `dist/`. Test against clean desktop VMs, including Qt plugins and host GL/XCB dependencies. Use a host with compatible glibc; these recipes are not universal cross-distribution binaries. AppImage starts the GUI when called without arguments.

## Android companion

Install JDK 17, Android SDK platform 35 + build tools 35.0.0 and Gradle 8.9. Set `ANDROID_HOME` and accept SDK licenses in the SDK manager. The project intentionally uses installed Gradle rather than a binary wrapper.

```sh
gradle -p android_companion :app:assembleDebug :app:lintDebug
```

Alternatively open `android_companion` in Android Studio. Debug APK: `android_companion/app/build/outputs/apk/debug/app-debug.apk`. Use an emulator or owned test phone with synthetic files. For release build `:app:assembleRelease`, sign outside the repository and verify the signature before installation. The companion uses scoped Storage Access Framework access; it does not require ADB. Pick a local tree, consent, scan, save a **new unencrypted ZIP outside that tree**, then transfer manually via USB and run `wa-recoverx import-archive ... --output NEW_FOLDER`. Cancelled or failed archives should be discarded. Backgrounding cancels active work. No USB service runs on the device.

## CI

`.github/workflows/verify.yml` defines Ubuntu/Windows tests, offscreen GUI checks, Python builds and Android debug compilation/lint. A manual workflow dispatch or `v*` tag requests EXE, DEB and Python artifacts. AppImage is a local recipe. CI does not sign or publish releases. Verify artifacts before distribution.
