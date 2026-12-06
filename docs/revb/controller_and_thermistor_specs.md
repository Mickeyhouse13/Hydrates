# Rev B stage: controller limits and MP-2444 thermistor dimensions (manufacturer-sourced)

Status: facts read from TE Technology manuals on 2026-11-25. The installed controller's model is still unconfirmed (nameplate not read), so the controller limits apply only to the model named in each row.

Sources:
- TC-36-25 RS485 manual: https://tetech.com/wp-content/uploads/2018/02/tc3625rs485manual.pdf (section 1 features, Appendix D p.56)
- TC-24-25 RS232 manual: https://tetech.com/wp-content/uploads/2020/09/3599-F-TC-24-25-RS232-manual.pdf
- Sensor attachment note: https://tetech.com/wp-content/uploads/2013/10/thermoelectric_temperature_controller_sensor_attachment_with_notes_on_thermocouples.pdf

## MP-2444 thermistor (TC-36-25 RS485 manual, Appendix D drawing)

| Property | Value |
|---|---|
| Construction | Polyimide tube, epoxy potted |
| Probe length | 0.25 in = 6.35 mm |
| Probe diameter | 0.035 in MAX = 0.89 mm |
| Leads | 2 x 32 AWG, 6 in (about 152 mm) long |
| Curve | TS-67 (15 kohm at 25 C: table gives 15000 ohm at 25 C) |
| Standard control range | -20 C to +100 C (for the standard-curve thermistor) |
| Lead insulation | Single-strand magnet wire with thin varnish; abrades easily, protect where it exits the hole |

The drawing labels the length as ".25" and the diameter as ".035 MAX" with "6" for the leads; inches are inferred from the decimal values and the page's "all dimensions in millimeters" note applying to the other two styles (MP-3193 shows 25.4 mm etc.). Measure the real probe with calipers before relying on this.

## Consequence for the CAD (differs from the earlier assumption)

The Rev B engineering report assumes a probe at least 18.1 mm long and at most 2.5 mm in diameter. The manufacturer drawing says the MP-2444 is only about 6.35 mm long and 0.89 mm diameter. The diameter fits the 2.5 mm bore with room to spare. The length does not fill it, so the probe will sit anywhere along the 18.1 mm bore unless it is located. Recommend: seat the probe at the bottom of the bore (0.6 mm of copper from the groove wall), fix it with thermal epoxy or grease, and route the 32 AWG leads out the +X face with strain relief. A smaller bore (about 1.2 mm) would hold the probe more tightly; this is a CAD change not yet made.

## Controller candidates

| | TC-36-25 RS485 | TC-24-25 RS232 |
|---|---|---|
| Output | Bi-directional solid-state H-bridge (heat and cool) | Bi-directional H-bridge |
| Max current | 25 A, up to 900 W; internal 25 A fuse | (0.1 to 25) A |
| Controller supply | 12 to 36 VDC | 12 to 28 VDC |
| TE device supply | 0 to 36 VDC (second supply option) | single supply |
| PWM | 2700 Hz | not read |
| MP-2444 listed | Yes (Appendix D) | Yes (appendix) |
| Interface | RS-485, default address 98; jumper gives 99 | RS-232 |

The repo's earlier note that the controller was seen at address 99 matches the RS-485 manual's jumper behaviour, which supports the TC-36-25 RS485 (or the TC-24-25 RS-485 family), not the USB TC-720.

Rev B TEC limits recorded in the engineering report (5.5 A current limit, 15 V voltage limit) sit inside the TC-36-25 RS485 and TC-24-25 ratings. The controller's absolute limits are not the safety limit: set the controller's own current and voltage limits to the TEC's rating and fit an external fuse sized for the TEC, as the manual instructs.

## Still open

- Read the controller nameplate and confirm model and protocol.
- Measure the real MP-2444 probe length and diameter.
- Confirm the MP-2444 curve (TS-67, 15 kohm) is selected in the controller.
