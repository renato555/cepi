"""How often someone may do what costs CEPI something: registering an app, signing in, uploading.

The counts are in this process's memory: every worker counts for itself, and a restart starts again
at zero. That is enough to stop a flood; what must be exact, such as the generated photos, is
counted in the database.

Visitors are counted by their address. It is the one uvicorn found, which believes X-Forwarded-For
only from the proxies in FORWARDED_ALLOW_IPS; nothing here reads an address from that header.
"""

import logging
import math
import time
from ipaddress import IPv6Address, ip_address
from threading import Lock

from starlette.requests import HTTPConnection

from cepi_api.config import get_settings

log = logging.getLogger(__name__)

# More than CEPI will see in an hour. What is dropped beyond that only starts counting again.
MAX_KEYS = 10_000


def _now() -> float:
    return time.monotonic()


class Limit:
    """At most `times` in `seconds` for each key, from its first time on."""

    def __init__(self, times: int, seconds: int) -> None:
        self.times = times
        self.seconds = seconds
        self._lock = Lock()
        # When each key's time started and how often it came since, the oldest first.
        self._counts: dict[str, tuple[float, int]] = {}

    def __len__(self) -> int:
        return len(self._counts)

    def hit(self, key: str) -> int | None:
        """Counts one more. None if that is fine, else the seconds until it is again."""
        with self._lock:
            now = _now()
            while self._counts:
                oldest = next(iter(self._counts))
                if now - self._counts[oldest][0] < self.seconds:
                    break
                del self._counts[oldest]
            start, count = self._counts.get(key, (now, 0))
            if count >= self.times:
                return max(1, math.ceil(start + self.seconds - now))
            if key not in self._counts and len(self._counts) >= MAX_KEYS:
                del self._counts[next(iter(self._counts))]
            self._counts[key] = (start, count + 1)
            return None

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()


# By address. People in one home or office share one, and everyone who connects CEPI in claude.ai
# comes from Anthropic's.
APP_REGISTRATIONS = Limit(20, 60 * 60)
SIGN_IN_STARTS = Limit(30, 10 * 60)
# Counted apart, so that whoever could start can also finish.
SIGN_IN_RETURNS = Limit(30, 10 * 60)
# By person.
PHOTO_UPLOADS = Limit(60, 60 * 60)

ALL = (APP_REGISTRATIONS, SIGN_IN_STARTS, SIGN_IN_RETURNS, PHOTO_UPLOADS)


_warned = False


def _warn_once(problem: str) -> None:
    global _warned
    if not _warned:
        _warned = True
        log.warning(
            "%s, so visitors may be counted as one and lock each other out. The proxy has to set "
            "X-Forwarded-For, and FORWARDED_ALLOW_IPS has to name it (see CLAUDE.md, App).",
            problem,
        )


def visitor(connection: HTTPConnection) -> str:
    """Who to count a request for that nobody is signed in for: its address, for IPv6 the /64."""
    host = connection.client.host if connection.client else ""
    try:
        address = ip_address(host)
    except ValueError:
        address = None

    # uvicorn takes the address from this header when it believes it.
    forwarded = connection.headers.getlist("x-forwarded-for")
    if forwarded and host not in ",".join(forwarded):
        _warn_once("X-Forwarded-For came from an address that isn't trusted")
    elif get_settings().cookies_secure and (address is None or not address.is_global):
        _warn_once("CEPI is on a public address, but a request came without its visitor's")

    if address is None:
        return "unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One home or server gets a whole /64 and can use any address in it.
        return f"{IPv6Address(int(address) >> 64 << 64)}/64"
    return str(address)
