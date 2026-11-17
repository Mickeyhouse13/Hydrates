"""Tests for the TE Technology TC-24-25-family RS-485 serial protocol encoder/decoder
(backend/mh100_app/adapters/te_rs485_protocol.py), added 2026-11-17. Validated byte-for-byte against TE
Technology's OWN worked example in the TC-24-25 Operation Manual Appendix F.II -- not invented test data,
the manufacturer's documented example. This module exists alongside tc720_protocol.py because the
"address 99" observation this repo recorded earlier does not fit the TC-720's point-to-point USB
protocol (no address field) but is explained exactly by this family's documented jumper-set setup
address -- see this module's docstring. Which protocol the real controller actually speaks is NOT
settled by these tests; they only confirm this module correctly implements the manual's documented
RS-485 protocol, as a candidate."""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters import te_rs485_protocol as P


def test_checksum_matches_the_manuals_worked_example():
    # Query body (address 01, command 01, zero-filled data) -> checksum 42, per the worked example.
    assert P.checksum("010100000000") == "42"
    # Response body (value 000003e8) -> checksum c0.
    assert P.checksum("000003e8") == "c0"


def test_encode_query_matches_the_manuals_read_input1_example():
    """Manual Appendix F.II: query INPUT1 at controller address 01 -> *01010000000042<CR>."""
    pkt = P.encode_query(address="01", command_code=P.COMMANDS["actual_temp_c"]["read"])
    assert pkt == "*01010000000042\r"


def test_decode_response_matches_the_manuals_input1_response():
    """Manual: response *000003e8c0^ decodes to 000003e8 hex = 1000 decimal = 100.0 (degF, per the
    manual's own worked example -- this family's command 01 is NOT the same scale/unit as the TC-720's
    command 01; see module docstring)."""
    resp = P.decode_response("*000003e8c0^")
    assert resp.checksum_ok is True
    assert resp.value_hex == "000003e8"
    assert resp.scaled() == 100.0


def test_decode_response_flags_a_bad_checksum_without_raising():
    resp = P.decode_response("*000003e8ff^")   # wrong checksum, should be c0
    assert resp.checksum_ok is False


def test_decode_response_rejects_a_malformed_frame():
    with pytest.raises(ValueError):
        P.decode_response("not a real frame")


def test_setup_and_universal_addresses_match_the_manuals_documented_meanings():
    """Manual Appendix C: 00 = universal/broadcast address; 99 = the jumper-set (JP1-4/JP1-1) address used
    to set up a newly added controller -- this is the specific, named explanation for this repo's earlier
    "observed address 99" finding that tc720_protocol.py's USB packet structure could not provide."""
    assert P.UNIVERSAL_ADDRESS == "00"
    assert P.SETUP_ADDRESS == "99"


def test_encode_write_round_trips_a_negative_value_via_32_bit_twos_complement():
    """-5.3 (at x10 scale: raw -53) -> 32-bit two's complement, and back."""
    pkt = P.encode_write(address="01", command_code="03", value=-5.3, scale=10)
    dddddddd = pkt[5:13]
    assert dddddddd == format((1 << 32) - 53, "08x")
    resp = P.decode_response(f"*{dddddddd}{P.checksum(dddddddd)}^")
    assert resp.scaled(scale=10) == -5.3


def test_this_protocol_is_not_interchangeable_with_the_tc720_protocol():
    """Different field widths (8-char data here vs 4-char for the TC-720) and an address field this one
    has and the TC-720's does not -- a query packet built here is a different length from one built by
    tc720_protocol for the same command code, which is the point: these are two real candidate protocols
    for two different controller families, not two encodings of the same thing."""
    from mh100_app.adapters import tc720_protocol as TC720
    tc720_query = TC720.encode_query(TC720.COMMANDS["actual_temp_c"]["read"])
    rs485_query = P.encode_query(address="01", command_code=P.COMMANDS["actual_temp_c"]["read"])
    assert len(tc720_query) != len(rs485_query)
