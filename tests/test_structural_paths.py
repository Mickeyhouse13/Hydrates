import pytest
from mh100.calculations import structural_paths as sp, isolation_supports as iso
from mh100.cad.parameters import Params

P = Params()


def rows(s=None):
    return {r["path"]: r for r in sp.inventory(P, s)}


def test_inventory_lists_every_path_with_a_number_or_a_reason():
    r = rows()
    for key in ("PEEK spacers (the single support system)", "support fasteners", "gas gap under the stack footprint", "radiation under the stack",
                "PT100 leads (3 sensors x 4 leads)", "TEC power leads (2)", "capillary silica + water to warm posts/fittings",
                "cold frame top -> warm lid (gas gap)", "cold cover -> lid window (gas gap)", "ArmaFlex lateral insulation", "frame edges to enclosure gas",
                "lid window gasket/seal", "purge inlet/outlet fittings", "feed/outlet tubing and fittings", "microscope/objective"):
        assert key in r
    for k in ("lid window gasket/seal", "purge inlet/outlet fittings", "feed/outlet tubing and fittings", "microscope/objective"):
        assert r[k]["G_W_per_K"] == 0.0 and len(r[k]["basis"]) > 20          # zero only with a stated reason, never silently negligible


def test_spacers_are_a_minor_part_of_the_total_and_screws_matter():
    plastic = rows(iso.Supports(fastener_material="peek"))
    steel = rows(iso.Supports(fastener_material="stainless"))
    assert plastic["PEEK spacers (the single support system)"]["Q_W"] == pytest.approx(0.099, abs=0.002)
    tot_p = sum(v["G_W_per_K"] for v in plastic.values())
    tot_s = sum(v["G_W_per_K"] for v in steel.values())
    assert plastic["PEEK spacers (the single support system)"]["G_W_per_K"] / tot_p < 0.25
    assert tot_s > 1.4 * tot_p


def test_only_the_spacer_set_is_a_solid_structural_link_to_warm_structures():
    solid = [k for k, v in rows().items() if v["mechanism"] == "conduction" and ("PEEK" in k or "fasteners" in k)]
    assert set(solid) == {"PEEK spacers (the single support system)", "support fasteners"}


def test_cover_on_the_cooled_assembly_beats_a_warm_cover_near_the_capillary():
    c = {r["config"]: r for r in sp.cover_configs(P)}
    a = next(v for k, v in c.items() if k.startswith("A "))
    for k, v in c.items():
        if k.startswith("C warm cover 0.1") or k.startswith("C warm cover 0.5") or k.startswith("C warm cover 1.0"):
            assert v["fluid_offset_K"] > a["fluid_offset_K"] + 1.0
    assert next(v for k, v in c.items() if k.startswith("C warm cover 0.1"))["fluid_offset_K"] > 10
    b = [v for k, v in c.items() if k.startswith("B ")]
    assert all(0.7 * a["frame_cover_load_W"] < v["frame_cover_load_W"] < 1.5 * a["frame_cover_load_W"] for v in b)     # no big win from a warm frame


def test_warm_cover_gap_trend():
    offs = [r["fluid_offset_K"] for r in sp.cover_configs(P) if r["config"].startswith("C ")]
    assert offs == sorted(offs, reverse=True)                                                           # larger gap -> smaller offset
