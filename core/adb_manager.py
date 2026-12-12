"""Read-only Android transport. Only enumerate known shared media roots."""

import re
import shlex
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from typing import BinaryIO

PACKAGES = {"com.whatsapp": "WhatsApp", "com.whatsapp.w4b": "WhatsApp Business"}
ROOTS = {
    pkg: (f"/sdcard/Android/media/{pkg}/{name}", f"/sdcard/{name}")
    for pkg, name in PACKAGES.items()
}
HELP = "Unlock phone, enable USB debugging and approve the RSA prompt. For MTP choose File transfer and mount or copy a folder."


def run(*args: str) -> str:
    p = subprocess.run(
        ["adb", *args], capture_output=True, text=True, timeout=20, errors="replace"
    )
    if p.returncode:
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
    def __init__(self, serial: str):
        if devices().get(serial) != "device":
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

    def paths(self, business: bool = False) -> Iterator[str]:
        for pkg, roots in ROOTS.items():
            if business and pkg != "com.whatsapp.w4b":
                continue
            for root in roots:
                quoted = shlex.quote(root)
                if self.shell(f"if test -d {quoted}; then echo yes; fi") != "yes":
                    continue
                raw = subprocess.run(
                    [
                        "adb",
                        "-s",
                        self.serial,
                        "shell",
                        "-T",
                        f"find {quoted} -type f -print0",
                    ],
                    capture_output=True,
                    timeout=180,
                    check=True,
                ).stdout
                if raw and not raw.endswith(b"\0"):
                    raise OSError("Incomplete device listing or permission denied")
                for item in raw.split(b"\0")[:-1]:
                    path = item.decode()
                    if not path.startswith(root + "/"):
                        raise OSError("Unexpected device path")
                    yield path

    @contextmanager
    def open(self, path: str) -> Iterator[tuple[BinaryIO, int, int]]:
        if ".." in path.split("/") or not any(
            path.startswith(r + "/") for roots in ROOTS.values() for r in roots
        ):
            raise ValueError("Outside shared roots")
        q = shlex.quote(path)
        stats = self.shell(
            f"test -f {q} && test ! -L {q} && stat -c '%s %Y' {q}"
        ).split()
        if len(stats) != 2 or not all(value.isdigit() for value in stats):
            raise OSError("File unavailable")
        # Shell v2 keeps stderr separate from file bytes and propagates exit status.
        with subprocess.Popen(
            ["adb", "-s", self.serial, "shell", "-T", f"cat {q}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as p:
            try:
                yield p.stdout, int(stats[0]), int(stats[1])
                if p.wait(timeout=15):
                    raise OSError("Device read failed")
            finally:
                if p.poll() is None:
                    p.kill()
