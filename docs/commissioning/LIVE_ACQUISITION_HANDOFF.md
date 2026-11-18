# MH-100 read-only LIVE acquisition commissioning packet

**Status:** OPERATIONS/INSTRUMENT EVIDENCE REQUEST — NOT A VERIFIED INSTRUMENT OR METHANE PROCEDURE.
Responsible NYU operator and laboratory owner must inspect the actual installed instruments. The remote software team cannot identify local COM ports, read LabSpec settings, or certify pressure operation from GitHub CI.

## 1. Information needed to connect existing sources

| Source | Minimum real evidence | Digital route | Still unverified |
|---|---|---|---|
| NI cDAQ-9171 / LabVIEW | screenshot of actual installed NI modules; exact VI channel mapping; one native, unmodified CSV export; units/pressure reference; timestamps and sampling frequency | `MH100_LIVE_DAQ_CSV_PATH` read-only | module slots, VI ownership, sensor calibration, row update/flush behavior |
| HORIBA LabRAM HR Evolution / LabSpec 6 | a REAL export containing at least 2 wavenumber/intensity points, saved format/version and acquisition settings | `MH100_LIVE_RAMAN_WATCH_DIR` TXT reader | file header, Raman exposure timestamp, 532nm optics, triggering, .spc exports |
| Microscope image | actual PNG/TIFF/JPEG exports, pixel-grid or certified calibration target results at selected objective, calibration uncertainty, image timestamps | `MH100_LIVE_CAMERA_IMAGE_DIR` read-only; `MH100_LIVE_CAMERA_UM_PER_PX`, `MH100_LIVE_CAMERA_SIGMA_UM_PER_PX` | image software export support, camera model, 10×/50× calibration and synchronized captures |
| TE controller | legible model nameplate, communication connector and host COM port; known standalone read-only setpoint/temperature response cross-checked to local display | `MH100_LIVE_TE_CONTROLLER_PROTOCOL_FAMILY=tc720|rs485`, port | which candidate protocol matches; electrical interlock independence |
| 2 × ISCO 65DM | front-panel model, real host software port occupancy, serial status protocol/vendor reference and conflict-free read-only ownership | no verified dedicated adapter; existing LabVIEW read-back may be safer | serial queries, actual port occupancy, pump communication safety |
| HORIBA physical microscope | actual removable specimen-plate dimensions/clamp/working distance and lens label, transmitted/reflected illumination path and scale photographs | V0-HORIBA-FIT evidence | base and optical objective compatibility — cannot infer from stage XY *travel* |

**No physical acquisition is required to use the SIMULATION/REPLAY demo.** All real tests should be performed under ordinary approved lab practices; do not pressurize methane or apply TEC preload solely to validate the dashboard.

## 2. LabVIEW CSV format contract (read-only bridge)

A representative schema (format example ONLY; the values here are not measurements):

```csv
t_s,p_up_bar,p_down_bar,t_rail_c,t_rail_setpoint_c,q_h2o_ul_min,q_ch4_sccm
0.000,50.00,49.99,5.10,5.00,1.00,0.10
0.500,50.00,49.99,5.09,5.00,1.00,0.10
```

These names are defined in `backend/mh100_app/channels.py` and checked against the frontend. **Pressure values are ABSOLUTE bar**; methane flow means sccm (0°C, 1 atm) and water flow means µL/min. Determine whether real LabVIEW outputs those exact units; never rename/convert fields by assumption. `t_s` must be finite and nonnegative. The current bridge accepts valid rows and marks old file reads stale; it does not infer missing channels, silently fill gaps, or timestamp a hardware conversion from a host poll.

**Never paste example rows into the real file while LIVE mode is presented as measurements.** Acquire and retain the original file to show provenance.

## 3. Commissioning acceptance steps (read-only)

1. Record an authorized equipment owner and computer hostname/asset ID, inventory models/ports and relevant software versions. Do not commit passwords, credentials, private host network configurations or license keys.
2. Acquire one original NI/LabVIEW file export without modifying instrument commands. Confirm real units and timestamps with the hardware front panel / software acquisition.
3. Import one original Raman text file and one original microscope image; record optical objective, calibration target, measurement uncertainty and acquisition/file timestamps independently.
4. Use the installed TE controller nameplate to select one candidate protocol and cross-check read-back against its display; DO NOT set temperatures through the dashboard or borrow an unknown serial port.
5. With process hardware in its normal safe/offline state, confirm LIVE mode only displays verified sources as measured and clearly reports unsupported/stale/unconfigured channels as absent. Verify timeout, disconnect, file truncation, re-export, and reconnect behavior.
6. Start a nonpressurized recording that is allowed by the laboratory owner; inspect every raw CSV+JSONL sample's `kind`, `source`, `quality`, `t_s`, host UNIX timestamp and any source-file modification timestamp. No stand-in test data may be called a real measurement.
7. Measure latencies and clock differences using a known external observable event and a signed witness log. Host file modification times alone **do not constitute synchronization**.
8. Attach raw evidence, checksum, reviewer/date and PASS/FAIL assessments. Any missing read-back, ambiguous units, instrument fault, wrong clock or undescribed sample is FAIL or NOT TESTED, never PASS.

## 4. Safety/engineering boundaries

The dashboard remains monitoring-only. A Bambu-printable surrogate never becomes a pressure-bearing part, the dry N₂ enclosure is not a pressure vessel, and software status cannot grant pressure setpoints, leak test approval, microscope fit, glass-window retention, relief or NYU EHS approval. All 15 qualification evidence gates remain OPEN in `docs/qualification/EVIDENCE_REGISTER.json` until original hardware evidence is reviewed. See GitHub issues #4–#10.
