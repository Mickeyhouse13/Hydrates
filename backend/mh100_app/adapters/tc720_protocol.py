"""TE Technology TC-720 serial protocol (Appendix B of TE Technology's own TC-720 Instruction Manual,
drawing #5252; publicly available at www.tetech.com). Added 2026-11-17 to resolve an audit finding: this
repo had assumed (docs/integration_architecture.md Sec.4, docs/MH100_instrument_integration_matrix.md)
that the controller's protocol was "Modbus RTU vs TE Technology proprietary -- UNKNOWN". It is neither
ambiguous nor Modbus: the manufacturer publishes a complete ASCII hex/checksum packet protocol over a
USB virtual COM port (the TC-720 uses an onboard FTDI FT232RL chip, which is consistent with the repo's
own prior observation of "COM9" -- an FTDI virtual COM port is exactly what that observation would look
like).

Serial parameters: 230400 baud, no parity, 1 start bit, 1 stop bit.

Packet structure (manual Appendix B.II-III):
    Write command:   (stx) CC DDDD SS (etx)
    Write response:  (stx) DDDD SS (ack)      -- echoes the value just written
    Query (read):    (stx) CC 0000 SS (etx)   -- data field is zero-filled
    Query response:  (stx) DDDD SS (ack)
    Bad checksum:    (stx) XXXX 60 (ack)

    stx = '*' (0x2a), etx = CR (0x0d), ack = '^' (0x5e).
    CC   = 2-char lowercase hex command code.
    DDDD = 4-char lowercase hex data value (16-bit, two's complement for negative numbers).
    SS   = 2-char lowercase hex checksum: the 8-bit (mod 256) sum of the ASCII values of every character
           between stx and etx EXCLUDING the checksum field itself (i.e. of "CCDDDD" for a command, or of
           "DDDD" for a response), formatted as two lowercase hex digits.

Verified against the manual's own two worked examples (Appendix B.III, both checked byte-for-byte in
tests/test_tc720_protocol.py):
    Read actual temperature (2.50 C):  query  *01000021\\r  ->  response *00fa27^
    Write set temperature to 10.00 C:  command *1c03e894\\r ->  response *03e800^

Command codes used here (manual Appendix B.IV; only the ones this repo's channels need):
    actual temperature (INPUT1):            read  01
    desired/set temperature (fixed setting): write 1c, read 50
    set-temperature readback:                read  06
    output enable/disable:                   write 30, read 64   (0=OFF, 1=ON)
    alarm status:                            read  03
    alarm latch clear:                       write 75

NOT covered here, and not guessed at: a verified command for TEC drive CURRENT in amps. The manual's
"MANUAL OUTPUT PWM COUNT" (write 40, read 74) reports a -511..511 power-output count (-100%..+100%), not
a current -- converting that to amps would need the supply voltage and TEC resistance, which this repo
does not have verified, so `tec_current_a` is deliberately left unmapped rather than estimated.

The repo's prior "observed COM9, address 99" note does not fit anywhere in this packet structure -- there
is no address/node field in it, consistent with this being a direct point-to-point USB connection (one
controller per virtual COM port), not a multi-drop bus.

UPDATE 2026-11-17, SAME DAY: this loose end is not just unexplained, it is evidence AGAINST this module
being the real controller. `te_rs485_protocol.py` (added later the same day) implements the sibling
TC-24-25-family RS-485 protocol, whose own manual documents "99" as a specific, named jumper-set setup
address -- a match this module cannot offer. See that module's docstring for the full comparison and the
one-glance physical check (nameplate, or USB-B vs RS-485 terminal on the rear panel) that would settle
which family the real unit belongs to without a lab measurement. This module is kept, tested, and used as
one of two real candidates -- not retracted -- because MP-2444 thermistor compatibility and general
TE Technology sourcing don't by themselves rule it out either.
"""
from __future__ import annotations

from dataclasses import dataclass

STX = "*"
ETX = "\r"
ACK = "^"

COMMANDS = {
    "actual_temp_c": {"read": "01"},
    "set_temp_c": {"write": "1c", "read": "50", "readback": "06"},
    "output_enable": {"write": "30", "read": "64"},
    "alarm_status": {"read": "03"},
    "alarm_clear": {"write": "75"},
}


def checksum(payload: str) -> str:
    """8-bit (mod 256) sum of ASCII values of `payload`, as two lowercase hex digits."""
    return format(sum(ord(c) for c in payload) % 256, "02x")


def encode_query(command_code: str) -> str:
    """Build a read/query packet: (stx) CC 0000 SS (etx)."""
    body = f"{command_code}0000"
    return f"{STX}{body}{checksum(body)}{ETX}"


def encode_write(command_code: str, value: float, scale: int = 100) -> str:
    """Build a write packet: (stx) CC DDDD SS (etx). `value` is multiplied by `scale` (manual: x100 for
    a two-decimal-place temperature) and encoded as a 16-bit two's-complement hex field."""
    raw = round(value * scale)
    if raw < 0:
        raw += 1 << 16
    if not (0 <= raw < 1 << 16):
        raise ValueError(f"value {value} (scaled {raw}) does not fit the 16-bit data field")
    dddd = format(raw, "04x")
    body = f"{command_code}{dddd}"
    return f"{STX}{body}{checksum(body)}{ETX}"


@dataclass
class DecodedResponse:
    value_raw: int
    value_hex: str
    checksum_ok: bool

    def scaled(self, scale: int = 100) -> float:
        return self.value_raw / scale


def decode_response(packet: str) -> DecodedResponse:
    """Parse a response packet: (stx) DDDD SS (ack). Raises ValueError if the frame markers don't match
    (never silently returns a value for a malformed frame)."""
    if not (packet.startswith(STX) and packet.endswith(ACK)):
        raise ValueError(f"malformed TC-720 response frame: {packet!r}")
    inner = packet[len(STX):-len(ACK)]
    if len(inner) != 6:
        raise ValueError(f"malformed TC-720 response frame (wrong length): {packet!r}")
    dddd, ss = inner[:4], inner[4:6]
    ok = ss == checksum(dddd)
    raw = int(dddd, 16)
    if raw >= 1 << 15:   # 16-bit two's complement -> signed
        raw -= 1 << 16
    return DecodedResponse(value_raw=raw, value_hex=dddd, checksum_ok=ok)
