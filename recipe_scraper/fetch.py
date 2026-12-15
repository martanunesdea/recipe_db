"""Download a recipe page (or read one saved from a browser)."""
from __future__ import annotations

import ipaddress
import os
import socket
import urllib.error
import urllib.parse
import urllib.request

# A normal desktop browser identity: several recipe sites refuse requests
# that announce themselves as scripts.
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}

_SAVE_HINT = (
    "Open the page in your browser, save it (File > Save Page As, 'Web Page, "
    "HTML only') and use the saved .html file instead."
)


class FetchError(Exception):
    """The page could not be downloaded."""


class BlockedError(FetchError):
    """The site refused an automated request (bot protection)."""


def _looks_blocked(html: str) -> bool:
    head = html[:5000].lower()
    return (
        "attention required! | cloudflare" in head
        or "just a moment..." in head
        or "cf-challenge" in head
        or ("access denied" in head and "reference #" in head)  # Akamai
    )


def check_public_url(url: str) -> None:
    """Raise FetchError unless *url* is http(s) on a public internet address.

    Used when the parser runs inside a web app, so a user can't make the
    server fetch pages from its own private network.
    """
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError(f"{url} is not a web address (it should start with https://).")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or 443)
    except socket.gaierror as err:
        raise FetchError(f"Could not find the site {parts.hostname}.") from err
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split("%")[0])
        if not address.is_global:
            raise FetchError(f"{parts.hostname} is not a public website.")


class _PublicOnlyRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_html(url: str, timeout: float = 20, public_only: bool = False) -> str:
    """Return the HTML of *url*. Raise FetchError / BlockedError on failure.

    With *public_only*, refuse private/local addresses, including redirects to them.
    """
    if public_only:
        check_public_url(url)
        opener = urllib.request.build_opener(_PublicOnlyRedirects)
    else:
        opener = urllib.request.build_opener()
    request = urllib.request.Request(url, headers=_HEADERS)
    try:
        with opener.open(request, timeout=timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            html = response.read().decode(charset, errors="replace")
    except urllib.error.HTTPError as err:
        if err.code in (401, 403, 429, 503):
            raise BlockedError(
                f"{url} refused the request (HTTP {err.code}). {_SAVE_HINT}"
            ) from err
        raise FetchError(f"{url} returned HTTP {err.code}.") from err
    except FetchError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        reason = getattr(err, "reason", err)
        raise FetchError(
            f"Could not download {url} ({reason}). {_SAVE_HINT}"
        ) from err

    if _looks_blocked(html):
        raise BlockedError(f"{url} returned a bot-check page. {_SAVE_HINT}")
    return html


def read_html_file(path: str) -> str:
    with open(os.path.expanduser(path), "rb") as f:
        return f.read().decode("utf-8", errors="replace")


def load(source: str) -> str:
    """*source* is either a URL or the path of a saved HTML file."""
    if source.startswith(("http://", "https://")):
        return fetch_html(source)
    return read_html_file(source)
