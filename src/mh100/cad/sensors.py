"""Sensor locations beyond the rail PT100s: humidity/dew-point probe port and upstream/downstream pressure transducer markers.
Envelopes only; wiring omitted. PT100s near the capillary measure rail temperature, not fluid temperature."""
from .common import Part, cyl_y


def build(p):
    ey = p.base[1] - 2 * p.enclosure_inset
    zp = (p.z_base_top + p.z_lid_bottom) / 2
    parts = [Part("humidity_dewpoint_probe", cyl_y(ey / 2, ey / 2 + 14.0, -40.0, zp, 8.0), "sensor", "sensor", provisional=True,
                  notes="enclosure dew-point/humidity probe port; measures enclosure gas, NOT methane-feed moisture")]
    tee_xt = -(p.fitting_x_inner + p.fitting_block[0] + p.tee_block[0] / 2)
    ty = p.tee_block[1]
    parts.append(Part("pressure_transducer_upstream", cyl_y(ty / 2 + p.tube_stub, ty / 2 + p.tube_stub + 16.0, tee_xt, 0, 8.0),
                      "sensor", "sensor", provisional=True, notes="upstream pressure marker (range/rating not selected)"))
    o_x = p.fitting_x_inner + p.fitting_block[0] + 5.0
    parts.append(Part("pressure_transducer_downstream", cyl_y(5 + p.tube_stub, 5 + p.tube_stub + 16.0, o_x, 0, 8.0), "sensor", "sensor",
                      provisional=True, notes="downstream pressure marker; dP = upstream - downstream"))
    return parts
