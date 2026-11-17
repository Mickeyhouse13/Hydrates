"""Tests for the TC-720 serial protocol encoder/decoder (backend/mh100_app/adapters/tc720_protocol.py),
added 2026-11-17. Validated byte-for-byte against TE Technology's OWN two worked examples in the TC-720
Instruction Manual Appendix B.III -- not invented test data, the manufacturer's documented examples."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters import tc720_protocol as P


def test_checksum_matches_the_manuals_worked_examples():
    assert P.checksum("010000") == "21"
    assert P.checksum("00fa") == "27"
    assert P.checksum("1c03e8") == "94"
    assert P.checksum("03e8") == "00"


def test_encode_query_matches_the_manuals_read_actual_temperature_example():
    """Manual Appendix B.III-C/D: query the actual (sensed) temperature -> *01000021<CR>."""
    pkt = P.encode_query(P.COMMANDS["actual_temp_c"]["read"])
    assert pkt == "*01000021\r"


def test_decode_response_matches_the_manuals_actual_temperature_response():
    """Manual: response *00fa27^ decodes to 00fa hex = 250 decimal = 2.50 C."""
    resp = P.decode_response("*00fa27^")
    assert resp.checksum_ok is True
    assert resp.value_hex == "00fa"
    assert resp.scaled() == 2.50


def test_encode_write_matches_the_manuals_set_temperature_example():
    """Manual Appendix B.III-A: write 10.00 C to the set-temperature command -> *1c03e894<CR>."""
    pkt = P.encode_write(P.COMMANDS["set_temp_c"]["write"], 10.00)
    assert pkt == "*1c03e894\r"


def test_decode_response_matches_the_manuals_write_echo_response():
    """Manual: the write-acknowledgement echoes the value just written: *03e800^ = 10.00 C."""
    resp = P.decode_response("*03e800^")
    assert resp.checksum_ok is True
    assert resp.scaled() == 10.00


def test_decode_response_flags_a_bad_checksum_without_raising():
    resp = P.decode_response("*00fa00^")   # wrong checksum, should be 27
    assert resp.checksum_ok is False


def test_decode_response_rejects_a_malformed_frame():
    import pytest
    with pytest.raises(ValueError):
        P.decode_response("not a real frame")


def test_negative_temperature_round_trips_via_twos_complement():
    """-5.25 C -> raw -525 -> 16-bit two's complement 0xfdf3, and back."""
    pkt = P.encode_write(P.COMMANDS["set_temp_c"]["write"], -5.25)
    dddd = pkt[3:7]
    assert dddd == format((1 << 16) - 525, "04x")
    resp = P.decode_response(f"*{dddd}{P.checksum(dddd)}^")
    assert resp.scaled() == -5.25
