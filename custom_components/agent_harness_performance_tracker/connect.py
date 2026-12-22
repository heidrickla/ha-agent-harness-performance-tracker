"""Connecting a computer: the one-time code, the script it fetches, and the
computers connected so far.

The Computers page and the setup's last screen make a code (`Codes`). The
command shown there fetches a script with it, which runs `installer/`. The
installer trades the code for a credential of that computer's own
(`Computers`), with which the computer reads each agent's settings and posts its
runs. The code is held in memory only, works once and for `CODE_MINUTES`. Of the
credential only a hash is kept, so no page, log or diagnostics can show it.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import re
import secrets
import time
import zipfile
from collections import deque
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

INSTALLER = Path(__file__).with_name("installer")
STORAGE_VERSION: Final = 1
CODE_MINUTES: Final = 10
CODE_RE = re.compile(r"[A-Za-z0-9_-]{16,64}")
HOST_RE = re.compile(
    r"(?:[A-Za-z0-9._-]{1,253}|\[[0-9A-Fa-f:]{2,39}\])(?::[0-9]{1,5})?"
)
# Wrong codes answered in one window, for each address they come from.
WRONG_LIMIT: Final = 10
WRONG_WINDOW_S: Final = 60
# A computer's last use is written to disk this long after it, once.
SEEN_SAVE_S: Final = 60
MAX_NAME: Final = 60
CONNECT_URL: Final = f"/api/{DOMAIN}/connect"
DISCONNECT_URL: Final = f"/api/{DOMAIN}/disconnect"
# Installed for the hooks on a Windows computer that has no Python; the hash is the
# one on python.org's release page.
WINDOWS_PYTHON: Final = (
    "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip"
)
WINDOWS_PYTHON_SHA256: Final = (
    "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
)

DATA_CONNECT: HassKey[Connect] = HassKey(f"{DOMAIN}_connect")


class Codes:
    """The one code that is out. A new one replaces it, so a command left on a
    screen stops working."""

    def __init__(self) -> None:
        self._code = ""
        self._until = 0.0
        # The address the command uses, and the agent whose setup asked for it.
        self.address = ""
        self.agent = ""
        self._wrong: deque[tuple[float, str]] = deque(maxlen=1000)

    def new(self, address: str, agent: str = "") -> str:
        self._code = secrets.token_urlsafe(18)
        self._until = time.time() + CODE_MINUTES * 60
        self.address, self.agent = address, agent
        return self._code

    def current(self) -> tuple[str, float] | None:
        """(the code, when it ends) while it can still be used."""
        if self._code and time.time() < self._until:
            return self._code, self._until
        return None

    def is_out(self, code: str) -> bool:
        """Whether this is the code, still unused."""
        current = self.current()
        return current is not None and hmac.compare_digest(
            current[0].encode(), code.encode()
        )

    def check(self, code: str, peer: str, use: bool) -> str | None:
        """Why the code is refused, or None when it is right; `use` ends it. A
        guesser is held up alone, so nobody else can keep a right code from
        working."""
        now = time.time()
        recent = sum(
            who == peer and now - when < WRONG_WINDOW_S for when, who in self._wrong
        )
        if recent >= WRONG_LIMIT:
            return "Too many wrong codes. Wait a minute, then run the command again"
        if self.is_out(code):
            if use:
                self._code = ""
            return None
        self._wrong.append((now, peer))
        return (
            "This command was already used or is too old. Get a new one on the "
            "Computers page and run that"
        )


@dataclass(slots=True)
class Computer:
    """One connected computer."""

    name: str
    token_sha256: str
    connected: str
    seen: str | None = None


class Computers:
    """The connected computers, each with a credential that ends alone."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, dict[str, Any]]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.computers", private=True
        )
        self._all: dict[str, Computer] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self._all = {key: Computer(**row) for key, row in data.items()}

    def _data(self) -> dict[str, dict[str, Any]]:
        return {
            key: {
                "name": c.name,
                "token_sha256": c.token_sha256,
                "connected": c.connected,
                "seen": c.seen,
            }
            for key, c in self._all.items()
        }

    async def async_add(self, name: str) -> tuple[str, str]:
        """(the name it is listed under, its credential, which is not kept)."""
        base = re.sub(r"[^A-Za-z0-9._-]+", "-", name.split(".")[0]).strip("-.")
        base = base[:MAX_NAME] or "computer"
        taken = {c.name for c in self._all.values()}
        name, number = base, 1
        while name in taken:
            number += 1
            name = f"{base}-{number}"
        token = secrets.token_urlsafe(32)
        self._all[secrets.token_hex(8)] = Computer(
            name, _digest(token), dt_util.utcnow().isoformat()
        )
        await self._store.async_save(self._data())
        return name, token

    def identify(self, header: str | None) -> str | None:
        """The id of the computer an Authorization header belongs to; its use is
        noted."""
        kind, _, token = (header or "").partition(" ")
        if kind.lower() != "bearer" or not token.strip():
            return None
        digest = _digest(token.strip())
        for key, computer in self._all.items():
            if hmac.compare_digest(computer.token_sha256, digest):
                computer.seen = dt_util.utcnow().isoformat()
                self._store.async_delay_save(self._data, SEEN_SAVE_S)
                return key
        return None

    async def async_remove(self, key: str) -> str | None:
        """End one computer's access; answers its name."""
        if (computer := self._all.pop(key, None)) is None:
            return None
        await self._store.async_save(self._data())
        return computer.name

    async def async_clear(self) -> None:
        """Forget every computer, with the last agent."""
        self._all.clear()
        await self._store.async_remove()

    def rows(self) -> list[dict[str, str | None]]:
        """What the page lists, never a hash."""
        return [
            {"id": key, "name": c.name, "connected": c.connected, "seen": c.seen}
            for key, c in self._all.items()
        ]


class Connect:
    """What the views, the setup flow and the entries share."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.codes = Codes()
        self.computers = Computers(hass)


@callback
def async_get(hass: HomeAssistant) -> Connect:
    """The one there is. The first agent's setup flow runs before `async_setup`."""
    return hass.data.setdefault(DATA_CONNECT, Connect(hass))


async def async_setup(hass: HomeAssistant) -> None:
    await async_get(hass).computers.async_load()


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def clean_address(typed: str) -> str | None:
    """The scheme, host and port in what a person typed or pasted, or None."""
    text = typed.strip()
    scheme, separator, rest = text.partition("://")
    if not separator:
        scheme, rest = "http", text
    host = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if scheme.lower() not in ("http", "https") or not HOST_RE.fullmatch(host):
        return None
    return f"{scheme.lower()}://{host}"


@dataclass(slots=True, frozen=True)
class Files:
    """What a computer fetches: the installer as one file Python runs, and the
    scripts that run it."""

    payload: bytes
    shell: str
    powershell: str


@cache
def files() -> Files:
    """Reads the disk, so it is called in the executor."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(INSTALLER.glob("*.py")):
            info = zipfile.ZipInfo(path.name, (2026, 1, 1, 0, 0, 0))
            bundle.writestr(info, path.read_bytes())
    return Files(
        out.getvalue(),
        (INSTALLER / "bootstrap.sh").read_text(encoding="utf-8"),
        (INSTALLER / "bootstrap.ps1").read_text(encoding="utf-8"),
    )


def script(text: str, url: str, action: str, code: str = "") -> str:
    """`url` and `code` are checked by the caller: neither holds a quote or a
    space."""
    args = f"'{action}' '{url}'" + (f" '{code}'" if code else "")
    for marker, value in (
        ("@PYTHON@", WINDOWS_PYTHON),
        ("@PYTHON_SHA256@", WINDOWS_PYTHON_SHA256),
        ("@CONNECT@", CONNECT_URL),
        ("@URL@", url),
        ("@ARGS@", args),
    ):
        text = text.replace(marker, value)
    return text


@dataclass(slots=True, frozen=True)
class Commands:
    """The one line to paste, for each kind of computer."""

    shell: str
    powershell: str


def _https(address: str, separator: str) -> str:
    return f"{separator}https" if address.startswith("https:") else ""


def connect_commands(address: str, code: str) -> Commands:
    query = f"?code={code}{_https(address, '&')}"
    return Commands(
        f'curl -fsS "{address}{CONNECT_URL}{query}" | sh',
        f'irm "{address}{CONNECT_URL}.ps1{query}" | iex',
    )


def disconnect_commands(address: str) -> Commands:
    query = _https(address, "?")
    return Commands(
        f'curl -fsS "{address}{DISCONNECT_URL}{query}" | sh',
        f'irm "{address}{DISCONNECT_URL}.ps1{query}" | iex',
    )
