"""Who gets to spend money and read the cook's own data.

There is exactly one answer: a request that arrived from a tailnet peer. No
passphrase, no session, no token — the TCP peer address is the whole of it. Two
checks then keep other websites' pages out of an owner's browser: a request to a
name that isn't Spice's is a visitor (`own_host`), and a write sent by another
site's page is refused (`own_origin`).

That is a deliberate narrowing. There used to be a shared code as well, typed
into an unlock sheet on first visit. But a code means the public hostname has a
door in it, and a door needs a lock, and a lock needs a screen, and the screen
needs copy explaining why it is there. Deleting the door deleted all four. What
remains on the public tunnel is read-only — the rack drawing, one frozen example
recipe and the cookbook — and there is nothing on it to guess your way past.

`X-Forwarded-For` is never consulted and must never be. This app is reachable
through a public Cloudflare tunnel at the same moment it is reachable on the
tailnet, so a header claiming a 100.x address would hand every stranger on the
internet a peer's privileges.
"""

from __future__ import annotations

import ipaddress

from . import config, db

# Tailscale hands every node an address in this range (RFC 6598 shared address
# space). It is the tailnet's own block, and nothing routes into it from the
# public internet.
TAILNET = ipaddress.ip_network('100.64.0.0/10')


def from_tailnet(remote_addr: str) -> bool:
    """Did this request arrive from a tailnet peer?

    Judged on the TCP peer address only. Requests through the public tunnel
    reach the app over loopback — cloudflared runs on this machine — so they
    present as 127.0.0.1 and are strangers, exactly like anyone else out there.
    """
    if not config.TRUST_TAILNET or not remote_addr:
        return False
    try:
        return ipaddress.ip_address(remote_addr) in TAILNET
    except ValueError:
        return False


def is_open() -> bool:
    """The development escape hatch, off unless `SPICE_OPEN=1`.

    Since a tailnet peer address is the only credential, a laptop running the
    Vite dev server against a loopback API can never authenticate — the API
    would 401 every private route and the whole owner-side of the app would be
    unreachable while building it.

    This is the one thing that can open the app without a peer address, so it is
    an explicit environment variable rather than a stored setting, it defaults
    off, and `serve()` prints a warning whenever it is on.
    """
    return config.OPEN_ACCESS


def _own_hosts(address) -> set:
    """Every name this server answers to. `address` is the socket's own."""
    machine = config.tailnet_name()
    return {h for h in ('127.0.0.1', 'localhost', address, machine,
                        machine.partition('.')[0]) if h}


def own_host(host, address) -> bool:
    """Was this request addressed to Spice by one of its own names?

    A hostile site can point its own domain at this machine's tailnet address. A
    browser on the tailnet then treats Spice as part of that site and lets its page
    read the answers. The peer address can't show it; the name asked for can.
    """
    name = str(host or '').partition(':')[0].lower().rstrip('.')
    # The address first: looking up the machine's name can start a program.
    return name in ('127.0.0.1', 'localhost', address) or name in _own_hosts(address)


def own_origin(origin, address, port) -> bool:
    """Was this write sent by Spice's own pages, or by something that isn't a browser?

    The peer address says which device a request came from, not which web page on it.
    Without this, any site open in a browser on the tailnet could archive recipes, and one
    that pointed its own name at this machine could do anything, asking included.
    Browsers put `Origin` on every write and a page can't alter it; scripts send none.

    `address` and `port` are the socket's own, never the `Host` header: a hostile site
    can point its own name at this machine, and then `Host` and `Origin` match.
    """
    if origin is None:
        return True
    suffix = '' if str(port) == '80' else f':{port}'   # browsers leave the default port out
    allowed = {f'http://{host}{suffix}' for host in _own_hosts(address)}
    if is_open():
        # The Vite dev server proxies /api here and passes the page's Origin on.
        allowed |= {'http://127.0.0.1:5181', 'http://localhost:5181'}
    return origin in allowed


def authorised(remote_addr: str, host, address) -> bool:
    """The single gate the API asks. Everything else is a stranger."""
    return is_open() or (from_tailnet(remote_addr) and own_host(host, address))


# ── the spend backstop ───────────────────────────────────────────────────────
# Independent of who is asking, because the failure it guards against is not a
# stranger at all: a retry loop or a stuck client can burn a lot of tokens
# quickly, and this app deliberately has no other rate limiting.

def asks_today() -> int:
    """Billed completions today — NOT finished recipes.

    Counting saved recipes made every failed ask free: the row is only written
    when the whole pipeline succeeds, while a failure still bills up to three
    completions through the schema fallback chain. The cap was blind to exactly
    the runaway it was written to stop.
    """
    return db.api_calls_today()


def daily_limit() -> int:
    """The cap, failing CLOSED on a value it cannot read.

    0 legitimately means "no cap", so returning 0 on a parse error silently
    disabled the only spend guard in the app. A stored value like '60.0' — which
    a JSON number produces — used to do exactly that. Falling back to the default
    keeps a broken setting safe rather than open.
    """
    raw = db.setting('daily_ask_limit')
    try:
        return max(0, int(float(raw)))
    except (TypeError, ValueError):
        return int(db.DEFAULT_SETTINGS['daily_ask_limit'])


def over_daily_limit() -> bool:
    limit = daily_limit()
    return bool(limit) and asks_today() >= limit
