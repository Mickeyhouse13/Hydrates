"""9.3 Optical observation window: cover glass and retaining frame. Window length/width are PARAMETERS.

Cover: fused-silica/sapphire not selected (thickness 0.5 mm within the objective's 0-1.2 mm correction range).
Frame: rests on the rail and insulation, relieves the capillary with a full-length channel, holds the cover from above.
"""
from .common import Part, box


def build(p):
    cx, cy = p.window_length / 2 + p.cover_margin, p.frame_opening_width / 2 + p.cover_margin
    cover = box(-cx, cx, -cy, cy, p.z_cover_bottom, p.z_cover_top)
    parts = [Part("optical_cover", cover, "optical_glass", "optical", transparent=True, provisional=True,
                  notes="material and optical grade not selected; gap to capillary set by cover_gap (best case 0)")]
    L = p.rail_length
    fy = p.frame_width / 2
    frame = box(-L / 2, L / 2, -fy, fy, p.z_rail_top, p.z_frame_top)
    frame = frame.cut(box(-p.window_length / 2, p.window_length / 2, -p.frame_opening_width / 2, p.frame_opening_width / 2,
                          p.z_rail_top - 1, p.z_frame_top + 1))                       # observation opening
    frame = frame.cut(box(-cx - 0.1, cx + 0.1, -cy - 0.1, cy + 0.1, p.z_rail_top - 1, p.z_cover_top))  # cover pocket
    frame = frame.cut(box(-L / 2 - 1, L / 2 + 1, -p.groove_width / 2, p.groove_width / 2, p.z_rail_top - 1,
                          p.r_max + p.groove_clearance))                              # capillary relief channel
    parts.append(Part("retaining_frame", frame, "aluminium", "optical", provisional=True,
                      notes="clamp force path and fasteners omitted; thermal contact strategy open"))
    return parts
