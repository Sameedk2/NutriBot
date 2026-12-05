import pytest

from app.core.client_ip import parse_networks, resolve_client_ip

TRUSTED = parse_networks(["10.0.0.0/8", "fd00::/8"])


def test_no_trusted_proxies_ignores_forwarded_header() -> None:
    assert resolve_client_ip("203.0.113.9", "1.2.3.4", ()) == "203.0.113.9"


def test_untrusted_peer_cannot_spoof_forwarded_for() -> None:
    assert resolve_client_ip("203.0.113.9", "1.2.3.4", TRUSTED) == "203.0.113.9"


def test_trusted_peer_uses_forwarded_client() -> None:
    assert resolve_client_ip("10.0.0.2", "198.51.100.7", TRUSTED) == "198.51.100.7"


def test_client_prepended_values_are_ignored() -> None:
    # The client sent "6.6.6.6"; the edge proxy appended the real peer it saw.
    assert resolve_client_ip("10.0.0.2", "6.6.6.6, 198.51.100.7", TRUSTED) == "198.51.100.7"


def test_trusted_hops_are_skipped_right_to_left() -> None:
    assert resolve_client_ip("10.0.0.2", "198.51.100.7, 10.1.1.1, 10.2.2.2", TRUSTED) == (
        "198.51.100.7"
    )


def test_all_hops_trusted_returns_leftmost() -> None:
    assert resolve_client_ip("10.0.0.2", "10.9.9.9, 10.1.1.1", TRUSTED) == "10.9.9.9"


@pytest.mark.parametrize("header", ["garbage", "198.51.100.7, not-an-ip", "", None])
def test_invalid_chain_falls_back_to_peer(header: str | None) -> None:
    assert resolve_client_ip("10.0.0.2", header, TRUSTED) == "10.0.0.2"


def test_ipv6_is_supported_and_family_mismatch_is_not_trusted() -> None:
    assert resolve_client_ip("fd00::1", "2001:db8::5", TRUSTED) == "2001:db8::5"
    assert resolve_client_ip("2001:db8::1", "1.2.3.4", TRUSTED) == "2001:db8::1"


@pytest.mark.parametrize("peer", [None, "", "not-an-ip"])
def test_missing_or_bad_peer_is_unknown(peer: str | None) -> None:
    assert resolve_client_ip(peer, "1.2.3.4", TRUSTED) == "unknown"
