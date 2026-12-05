"""Resolve the real client address behind (optional) trusted reverse proxies.

``X-Forwarded-For`` is attacker-controlled unless it was appended by infrastructure we
trust, so it is honoured only when the direct socket peer is a configured trusted proxy.
The chain is then walked right-to-left, skipping trusted hops; the first untrusted address
is the client. Anything the client prepended to the header stays to the left of it and is
never reached.
"""

import ipaddress
from collections.abc import Iterable

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

FORWARDED_FOR = "x-forwarded-for"


def parse_networks(entries: Iterable[str]) -> tuple[IPNetwork, ...]:
    return tuple(ipaddress.ip_network(entry, strict=False) for entry in entries)


def _parse_ip(value: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_trusted(ip: IPAddress, trusted: tuple[IPNetwork, ...]) -> bool:
    return any(ip.version == net.version and ip in net for net in trusted)


def resolve_client_ip(
    peer: str | None, forwarded_for: str | None, trusted: tuple[IPNetwork, ...]
) -> str:
    """Return the client IP string to rate-limit on (``"unknown"`` if there is none)."""
    peer_ip = _parse_ip(peer) if peer else None
    if peer_ip is None:
        return "unknown"
    if not trusted or not forwarded_for or not _is_trusted(peer_ip, trusted):
        return str(peer_ip)
    for raw in reversed(forwarded_for.split(",")):
        hop = _parse_ip(raw)
        if hop is None:
            # Garbage in the chain: stop trusting it and fall back to the last good hop.
            return str(peer_ip)
        if not _is_trusted(hop, trusted):
            return str(hop)
        peer_ip = hop
    # Every hop was a trusted proxy: the leftmost is the best answer available.
    return str(peer_ip)
