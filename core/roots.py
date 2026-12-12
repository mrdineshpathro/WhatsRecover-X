"""Fail-closed Android path policy shared by discovery, hashing and export."""

import re
import shlex

INTERNAL = ("/sdcard", "/storage/emulated/0")
PACKAGES = {"com.whatsapp": "WhatsApp", "com.whatsapp.w4b": "WhatsApp Business"}
VOLUME = re.compile(
    r"(?:[a-fA-F0-9]{4}-[a-fA-F0-9]{4}|[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12})"
)


def split(path: str) -> tuple[str, str]:
    """Reject non-normal paths instead of silently resolving dot segments."""
    if (
        "\0" in path
        or not path.startswith("/")
        or any(p in ("", ".", "..") for p in path[1:].split("/"))
    ):
        raise ValueError("Expected an absolute normalized Android path")
    for base in INTERNAL:
        if path.startswith(base + "/"):
            return base, path[len(base) + 1 :]
    parts = path.split("/", 3)
    if len(parts) == 4 and parts[1] == "storage" and VOLUME.fullmatch(parts[2]):
        return "/storage/" + parts[2], parts[3]
    raise ValueError("Not a supported public storage path")


def relative(path: str) -> str:
    base, rest = split(path)
    return rest if base in INTERNAL else base[1:] + "/" + rest


def identity(path: str) -> tuple[str, str]:
    base, rest = split(path)
    return ("internal" if base in INTERNAL else base, rest)


def defaults(base: str, business: bool = False) -> list[str]:
    return [
        base + "/" + suffix
        for pkg, name in PACKAGES.items()
        if not business or pkg.endswith(".w4b")
        for suffix in ("Android/media/" + pkg, name)
    ]


def approved(root: str, business: bool = False) -> str:
    """Extra grants must name one WhatsApp tree or a dedicated export directory."""
    root = root.removesuffix("/")
    base, rest = split(root)
    if root in defaults(base, business) or (
        base not in INTERNAL
        and any(root.startswith(parent + "/") for parent in defaults(base, business))
    ):
        return root
    parts = rest.split("/")
    if not business and (
        (
            len(parts) > 1
            and parts[0] in ("Download", "Downloads", "Documents", "Backups", "Exports")
        )
        or re.fullmatch(
            r"(?:(?:WhatsApp (?:Business )?)?(?:Backups?|Exports?)|(?:WhatsApp (?:Business )?|Exported )Chats?)",
            parts[0],
            re.I,
        )
    ):
        return root
    raise ValueError(
        "Approve a WhatsApp directory or a dedicated export folder such as /sdcard/Download/Chats"
    )


def candidates(extra: tuple[str, ...] = (), business: bool = False) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            [r for base in INTERNAL for r in defaults(base, business)]
            + [approved(r, business) for r in extra]
        )
    )


def owner(path: str, roots: tuple[str, ...]) -> str:
    split(path)
    for root in roots:
        if path.startswith(root + "/"):
            return root
    raise ValueError("File outside approved storage roots")


def guard(path: str) -> str:
    """Check canonical identity in the same remote shell as find/stat/cat.

    The sentinel retains trailing newlines in command substitution. Only the
    two known internal mount spellings may differ; no directory redirection.
    """
    base, rest = split(path)
    bases = INTERNAL if base in INTERNAL else (base,)
    q = shlex.quote(path)
    expected = [shlex.quote(b + "/" + rest + "\n.") for b in bases]
    matches = " || ".join(f'test "$resolved" = {value}' for value in expected)
    return f"test ! -L {q} && resolved=$(realpath {q} && printf .) && ( {matches} )"
