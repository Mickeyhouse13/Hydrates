
## Bronkhorst ML120 read-only driver (added on branch `claude/bronkhorst-propar-driver`)

Implemented from manual 9.17.027 (RS232 / ProPar ASCII, 38400 baud). Read-only: only reads on an allow-list
(fmeasure, temperature, capacity unit, fluid name, serial, model, firmware, usertag) can be encoded.

```
MH100_LIVE_BRONKHORST_PORT=COM4        # baud defaults to 38400 (override: MH100_LIVE_BRONKHORST_BAUD)
```

The flow is published as `bronkhorst_water_mass_flow` in g/h only after the instrument's own capacity unit is
read and recognised; otherwise no flow is published and the instrument status says why. Temperature is
`bronkhorst_temperature_c` (meter body, not reactor).

Status: request/answer frames match the manual's examples in tests. **Real reading from Noah13 is still Pending**
(serial, model, capacity unit, fluid, and a live value vs. the meter's expectation).
