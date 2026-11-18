"""TE Technology TC-24-25-family RS-485 serial protocol (Appendix F "Serial Communications" and
Appendix C "Communications Port Address Assignments" of TE Technology's own TC-24-25 Operation Manual;
publicly available via manualsdir.com). Added 2026-11-17.

WHY THIS MODULE EXISTS (do not skip): `tc720_protocol.py`, added earlier the same day, resolved this
repo's "protocol UNKNOWN" finding by implementing the TC-720's documented USB protocol -- but its own
docstring flagged an unexplained loose end: the repo's prior lab observation "address 99" does not fit
anywhere in the TC-720's packet structure, which has no address/node field at all (a direct point-to-point
USB connection has no need for one). Chen et al. 2017 (the source paper for this apparatus) also describes
the controller as "TE Technology RS485", not USB -- a discrepancy `tc720_protocol.py` left open rather than
invented away.

Both loose ends point the same way. TE Technology's TC-24-25 (and the sibling TC-24-10/TC-36-25-RS485
family) is genuinely RS-485, multi-drop, and address-based -- and its own manual documents "99" as a
SPECIFIC, named address: "Placing a jumper between pins JP1-4 and JP1-1 on the host controller will
initiate a 99 Communications Port Address code, when the controller is powered. This code is used to
set-up [a] newly added controller to the serial link" (Appendix C). "00" is the universal/broadcast
address; 01-98 are individual controllers on the chain. A GUI field showing "address 99" is therefore
fully explained by this family in a way it is NOT explained by the TC-720 -- this is a specific,
falsifiable match, not a vague resemblance.

This does NOT make the TC-720 identification wrong with certainty, and does NOT make this module right
with certainty -- see the CONFIDENCE note below. MP-2444 is explicitly a compatible thermistor for BOTH
families (TC-720 Appendix A; TC-24-10/TC-48-20 thermistor-styles pages), so the thermistor pairing in the
source paper cannot disambiguate between them. What tips the balance toward THIS module is specific: the
address-99 jumper-setup code has a name and a purpose in this family's manual and none at all in the
TC-720's.

CONFIDENCE / WHAT WOULD SETTLE THIS WITHOUT A LAB MEASUREMENT: reading the model number off the physical
unit's nameplate, or noting whether its rear panel has a USB-B port (TC-720) or a screw-terminal/RJ11
RS-485 port (TC-24-25 family), settles this outright. That is a one-glance physical check, not a lab
measurement or a regulation-performance test -- flagged here as the cheap, concrete way to close this,
not left as an open-ended "needs the lab" item.

Serial parameters (Appendix F, confirmed by the manual's own worked example): 9600 baud, no parity, 1
start bit, 1 stop bit -- NOTE this is far slower than the TC-720's 230400 baud; the two are not
interchangeable at the wire level even before the packet format is considered.

Packet structure (manual Appendix F, address field per Appendix C -- CONFIRMED against the manual's own
worked example below; an earlier draft of this module wrongly omitted the query's data field based on the
appendix's prose summary alone, which this worked example corrects):
    Write command:   (stx) AA CC DDDDDDDD SS (etx)
    Write response:  (stx) DDDDDDDD SS (ack)      -- echoes the value just written
    Query (read):    (stx) AA CC DDDDDDDD SS (etx) -- data field zero-filled for a query, NOT omitted
    Query response:  (stx) DDDDDDDD SS (ack)
    Bad checksum:    (stx) XXXXXXXX c0 (ack)       -- eight literal 'X' characters, checksum of those X's

    stx = '*' (0x2a), etx = CR (0x0d), ack = '^' (0x5e).
    AA        = 2-char lowercase hex controller address (00 = universal/broadcast; 01-98 = individual
                controllers on an RS-485 chain; 99 = jumper-set "newly added controller" setup address).
    CC        = 2-char lowercase hex command code.
    DDDDDDDD  = 8-char lowercase hex data value (32-bit, two's complement for negative numbers) -- NOTE
                this is twice the width of the TC-720's 4-char DDDD field.
    SS        = 2-char lowercase hex checksum: 8-bit (mod 256) sum of the ASCII values of every character
                between stx and etx EXCLUDING the checksum field itself, as two lowercase hex digits --
                the same algorithm as `tc720_protocol.checksum`, just applied to a different-width body.

Verified against the manual's own worked example (Appendix F.II, checked byte-for-byte in
tests/test_te_rs485_protocol.py):
    Read INPUT1 (controlled input value) at address 01: query *01010000000042\\r -> response *000003e8c0^
    (decodes to 1000 -> divide by 10.0 -> 100.0 degF; the manual's example controller reports in Fahrenheit
    with command 01, unlike the TC-720's command 01 which reports Celsius x100 -- do not assume the two
    families share scale factors just because they share a command-code number).

Command codes used here (manual Appendix F; only the ones this repo's channels need, by analogy with
tc720_protocol's channel set -- NOT independently re-derived from the full TC-24-25 command table, which
this repo has not transcribed in full):
    INPUT1 (controlled/primary sensor):      read 01
    DESIRED CONTROL SETTING (setpoint):      read 03  (write command not transcribed here)

NOT covered here: a verified command for TEC drive current in amps, for the same reason as
`tc720_protocol.py` -- no such command has been found and transcribed, so it is not guessed at.
"""
from __future__ import annotations

from dataclasses import dataclass

STX = "*"
ETX = "\r"
ACK = "^"

UNIVERSAL_ADDRESS = "00"
SETUP_ADDRESS = "99"   # jumper JP1-4/JP1-1: "newly added controller" setup code (manual Appendix C)

COMMANDS = {
    "actual_temp_c": {"read": "01"},   # NOTE: scale/units not independently confirmed for this family;
                                        # see module docstring -- the worked example used is Fahrenheit.
    "set_temp_c": {"read": "03"},
}


def checksum(payload: str) -> str:
    """8-bit (mod 256) sum of ASCII values of `payload`, as two lowercase hex digits. Identical algorithm
    to `tc720_protocol.checksum`; kept as a separate function so this module has no import dependency on
    that one (the two protocols are not interchangeable and should not be conflated by a shared helper)."""
    return format(sum(ord(c) for c in payload) % 256, "02x")


def encode_query(address: str, command_code: str) -> str:
    """Build a read/query packet: (stx) AA CC DDDDDDDD SS (etx), with the data field zero-filled (verified
    against the manual's own worked example -- the query is NOT shorter than a write; only the DATA
    VALUE is zero, the field width is the same)."""
    body = f"{address}{command_code}{'0' * 8}"
    return f"{STX}{body}{checksum(body)}{ETX}"


def encode_write(address: str, command_code: str, value: float, scale: int = 10) -> str:
    """Build a write packet: (stx) AA CC DDDDDDDD SS (etx). `value` is multiplied by `scale` (the manual's
    worked example uses x10 for a one-decimal-place Fahrenheit value; a x100 two-decimal Celsius command,
    if this family supports one, would need `scale=100` -- not confirmed here) and encoded as a 32-bit
    two's-complement hex field."""
    raw = round(value * scale)
    if raw < 0:
        raw += 1 << 32
    if not (0 <= raw < 1 << 32):
        raise ValueError(f"value {value} (scaled {raw}) does not fit the 32-bit data field")
    dddddddd = format(raw, "08x")
    body = f"{address}{command_code}{dddddddd}"
    return f"{STX}{body}{checksum(body)}{ETX}"


@dataclass
class DecodedResponse:
    value_raw: int
    value_hex: str
    checksum_ok: bool

    def scaled(self, scale: int = 10) -> float:
        return self.value_raw / scale


def decode_response(packet: str) -> DecodedResponse:
    """Parse a response packet: (stx) DDDDDDDD SS (ack). Raises ValueError if the frame markers don't
    match (never silently returns a value for a malformed frame)."""
    if not (packet.startswith(STX) and packet.endswith(ACK)):
        raise ValueError(f"malformed TC-24-25-family response frame: {packet!r}")
    inner = packet[len(STX):-len(ACK)]
    if len(inner) != 10:
        raise ValueError(f"malformed TC-24-25-family response frame (wrong length): {packet!r}")
    dddddddd, ss = inner[:8], inner[8:10]
    ok = ss == checksum(dddddddd)
    raw = int(dddddddd, 16)
    if raw >= 1 << 31:   # 32-bit two's complement -> signed
        raw -= 1 << 32
    return DecodedResponse(value_raw=raw, value_hex=dddddddd, checksum_ok=ok)
