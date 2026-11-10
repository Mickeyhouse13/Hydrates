"""9.4 Capillary supports: two grooved posts inside the enclosure and two end brackets carrying the fittings.

The 200 mm capillary is longer than the 120 mm base, so each end overhangs by 40 mm; the L-brackets bolt to the base end faces
and carry the fitting blocks (finding recorded in docs/design_basis.md). All provisional: loads, stiffness and thermal expansion
are NOT analysed yet.
"""
from .common import Part, box


def build(p):
    parts = []
    L = p.base[0]
    for sgn, tag in ((-1, "inlet"), (1, "outlet")):
        xa, xb = sgn * p.post_x - p.post_size[0] / 2, sgn * p.post_x + p.post_size[0] / 2
        post = box(xa, xb, -p.post_size[1] / 2, p.post_size[1] / 2, p.z_base_top, -0.05)
        post = post.cut(box(xa - 1, xb + 1, -p.groove_width / 2, p.groove_width / 2, p.z_groove_bottom, 1.0))
        parts.append(Part(f"capillary_post_{tag}", post, "peek", "structure", provisional=True,
                          notes="grooved catch support; capillary free span between posts and rail is unanalysed"))
        bz = p.fitting_block[2]
        length = p.bracket_length + (p.warm_block[0] + 10.0 if sgn > 0 else 0.0)
        x0, x1 = (L / 2, L / 2 + length) if sgn > 0 else (-(L / 2 + length), -L / 2)
        t = 3.0
        plate = box(x0, x1, -10, 10, -bz / 2 - t, -bz / 2)
        riser_x0, riser_x1 = (L / 2, L / 2 + t) if sgn > 0 else (-(L / 2 + t), -L / 2)
        riser = box(riser_x0, riser_x1, -10, 10, p.z_base_bottom, -bz / 2)
        parts.append(Part(f"end_bracket_{tag}", plate.union(riser), "aluminium", "structure", provisional=True,
                          notes="L-bracket against the base end face; fasteners omitted"))
    return parts
