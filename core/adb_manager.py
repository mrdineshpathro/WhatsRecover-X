"""Read-only Android transport. Only enumerate known shared media roots."""

import re
import shlex
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Event, Lock, Thread
from typing import BinaryIO

from core.roots import PACKAGES, VOLUME, candidates, guard, identity, owner

HELP = "Unlock phone, enable USB debugging and approve the RSA prompt. For MTP choose File transfer and mount or copy a folder."


def run(*args: str) -> str:
    p = subprocess.run(
        ["adb", *args], capture_output=True, text=True, timeout=20, errors="replace"
    )
    if p.returncode:
        if "permission denied" in p.stderr.lower():
            raise PermissionError("Android denied read access")
        raise OSError("ADB command failed. " + HELP)
    return p.stdout.strip()


def devices() -> dict[str, str]:
    return {
        parts[0]: parts[1]
        for line in run("devices").splitlines()[1:]
        if len(parts := line.split()) >= 2
    }


def connect(address: str, pair: bool = False) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9.-]+:[0-9]{1,5}", address):
        raise ValueError("Expected host:port")
    if pair:
        subprocess.run(["adb", "pair", address], check=True, timeout=120)
        return "Pair command completed. Connect using the debugging port."
    return run("connect", address)


class Phone:
    def __init__(
        self,
        serial: str,
        extra: tuple[str, ...] = (),
        business: bool = False,
        reconnect: int = 10,
        check=None,
    ):
        self.roots = candidates(extra, business)
        self.access: dict[str, str] = {}
        self.reconnect = reconnect
        self.check = check
        self.lock = Lock()
        self.disconnected = False
        if not serial or devices().get(serial) != "device":
            raise PermissionError(HELP)
        self.serial = serial

    def shell(self, cmd: str) -> str:
        return run("-s", self.serial, "shell", cmd)

    def info(self) -> dict:
        result = {
            key: self.shell("getprop " + prop)
            for key, prop in [
                ("Manufacturer", "ro.product.manufacturer"),
                ("Model", "ro.product.model"),
                ("Android", "ro.build.version.release"),
            ]
        }
        result["Battery"] = self.shell("dumpsys battery | grep level")
        result["Storage (KiB)"] = self.shell("df -k /sdcard")
        packages = self.shell("pm list packages whatsapp").splitlines()
        for pkg, name in PACKAGES.items():
            result[name] = "Detected" if "package:" + pkg in packages else "Not listed"
        return result

    def volumes(self) -> list[str]:
        """Read public volume IDs, never enumerate their contents implicitly."""
        result = []
        for line in self.shell("sm list-volumes public").splitlines():
            fields = line.split()
            if (
                len(fields) == 3
                and fields[1] in ("mounted", "mounted_ro")
                and VOLUME.fullmatch(fields[2])
            ):
                result.append("/storage/" + fields[2])
        return result

    def retry(self, operation):
        """Retry a whole read once after a transport failure on this serial only."""
        if self.disconnected:
            raise ConnectionError("Device disconnected")
        try:
            return operation()
        except (InterruptedError, PermissionError):
            raise
        except (OSError, subprocess.TimeoutExpired):
            with self.lock:
                if self.disconnected:
                    raise ConnectionError("Device disconnected")
                deadline = time.monotonic() + self.reconnect
                while True:
                    if self.check:
                        self.check()
                    state = devices().get(self.serial)
                    if state == "device":
                        break
                    if state == "unauthorized":
                        self.disconnected = True
                        raise PermissionError(HELP)
                    if time.monotonic() >= deadline:
                        self.disconnected = True
                        raise ConnectionError("Reconnect the same device and retry")
                    time.sleep(0.4)
            return operation()

    def probe(self, root: str) -> str:
        if root not in self.roots:
            raise ValueError("Unapproved root")
        q = shlex.quote(root)
        result = self.shell(
            f"if test -d {q}; then if test -r {q} && test -x {q} && {guard(root)}; then echo accessible; else echo denied; fi; else echo missing; fi"
        )
        return (
            result if result in ("accessible", "missing", "denied") else "unavailable"
        )

    def discover(self) -> dict[str, str]:
        for root in self.roots:
            if self.check:
                self.check()
            try:
                self.access[root] = self.retry(lambda: self.probe(root))
            except InterruptedError:
                raise
            except (OSError, subprocess.TimeoutExpired):
                self.access[root] = "unavailable"
        return self.access

    def listing(self, root: str) -> tuple[list[str], bool]:
        if root not in self.roots:
            raise ValueError("Unapproved root")
        q = shlex.quote(root)
        result = subprocess.run(
            [
                "adb",
                "-s",
                self.serial,
                "shell",
                "-T",
                f"{guard(root)} && test -r {q} && test -x {q} && find {q} -xdev -type f -print0",
            ],
            capture_output=True,
            timeout=180,
        )
        raw = result.stdout
        if result.returncode and (not raw or devices().get(self.serial) != "device"):
            raise OSError("Directory unavailable")
        if raw and not raw.endswith(b"\0"):
            raise OSError("Interrupted directory listing")
        paths = []
        partial = bool(result.returncode or result.stderr)
        for item in raw.split(b"\0")[:-1]:
            try:
                path = item.decode("utf-8")
                owner(path, (root,))
            except ValueError:
                partial = True
                continue
            paths.append(path)
        return paths, partial

    def paths(self) -> Iterator[str]:
        self.discover()
        complete = set()
        seen = set()
        for root, status in sorted(
            self.access.items(), key=lambda item: identity(item[0])[1].count("/")
        ):
            if self.check:
                self.check()
            if status != "accessible":
                continue
            key = identity(root)
            if key in complete or any(
                volume == key[0] and key[1].startswith(parent + "/")
                for volume, parent in complete
            ):
                self.access[root] = "alias"
                continue
            try:
                paths, partial = self.retry(lambda: self.listing(root))
            except InterruptedError:
                raise
            except (OSError, subprocess.TimeoutExpired):
                self.access[root] = "unavailable"
                continue
            if partial:
                self.access[root] = "partial"
            else:
                complete.add(key)
            for path in paths:
                file_key = identity(path)
                if file_key not in seen:
                    seen.add(file_key)
                    yield path

    def stat(self, path: str) -> tuple[int, int]:
        owner(path, self.roots)
        q = shlex.quote(path)
        stats = self.shell(
            f"{guard(path)} && test -f {q} && ( if test -r {q}; then stat -c '%s %Y' {q}; else echo denied; fi )"
        ).split()
        if stats == ["denied"]:
            raise PermissionError("Android denied read access")
        if len(stats) != 2 or not all(s.isdigit() for s in stats):
            raise OSError("File unavailable")
        return int(stats[0]), int(stats[1])

    @contextmanager
    def open(self, path: str) -> Iterator[tuple[BinaryIO, int, int]]:
        size, modified = self.stat(path)
        q = shlex.quote(path)
        command = f"{guard(path)} && test -f {q} && test -r {q} && cat {q}"
        with subprocess.Popen(
            ["adb", "-s", self.serial, "shell", "-T", command],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as p:
            done = Event()

            def monitor():
                # A stalled pipe does not reach the streaming cancellation checks.
                while not done.wait(2):
                    try:
                        online = devices().get(self.serial) == "device"
                    except (OSError, subprocess.TimeoutExpired):
                        online = False
                    if not online and not done.is_set():
                        p.kill()
                        return

            watcher = Thread(target=monitor, daemon=True)
            watcher.start()
            try:
                yield p.stdout, size, modified
                if p.wait(timeout=15):
                    raise OSError("Device read failed")
                if self.stat(path) != (size, modified):
                    raise OSError("File changed during transfer")
            finally:
                done.set()
                if p.poll() is None:
                    p.kill()
