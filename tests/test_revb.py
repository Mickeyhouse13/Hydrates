"""Rev B regression tests — capillary platform selector, K1/K2 scenarios, and §7 fluidics.

The dominant concerns are the ones the ECR is emphatic about: (1) the K1/K2 dimensional ambiguity is
carried as two explicit scenarios and never silently resolved; (2) nothing reads a methane-pressure
qualification out of a melting-point glass tube or out of the P-712 catalog rating; (3) the
single-phase ΔP is labelled reference-only; and (4) the existing fused-silica design is unchanged.
"""
import math

import pytest

from mh100.cad.revb_capillary import (
    FUSED_SILICA, KIMBLE_GLASS, K1, K2, P712, CapillaryPlatform, SCENARIOS,
)
from mh100.calculations import revb_fluidics as rf


class TestScenarios:
    def test_k1_is_id_basis_k2_is_od_basis(self):
        # K1: 1.5–1.8 quoted as ID → OD = ID + 2*wall = 1.9–2.2
        assert (K1.id_min_mm, K1.id_max_mm) == (1.5, 1.8)
        assert K1.od_min_mm == pytest.approx(1.9) and K1.od_max_mm == pytest.approx(2.2)
        # K2: 1.5–1.8 quoted as OD → ID = OD − 2*wall = 1.1–1.4
        assert (K2.od_min_mm, K2.od_max_mm) == (1.5, 1.8)
        assert K2.id_min_mm == pytest.approx(1.1) and K2.id_max_mm == pytest.approx(1.4)

    def test_both_scenarios_present_neither_chosen(self):
        assert set(SCENARIOS) == {"K1", "K2"}
        for s in SCENARIOS.values():
            assert s.status == "PUBLISHED-UNVERIFIED"

    def test_wall_is_nominal_020(self):
        assert K1.wall_mm == 0.20 and K2.wall_mm == 0.20


class TestPlatformSelector:
    def test_fused_silica_is_the_existing_design(self):
        p = CapillaryPlatform(config=FUSED_SILICA)
        assert p.id_range_mm == (0.1, 0.1)          # Params.capillary_id
        assert p.od_range_mm == (0.363, 0.363)      # Params.finished_od
        assert "fused silica" in p.material

    def test_kimble_requires_a_scenario(self):
        with pytest.raises(ValueError):
            CapillaryPlatform(config=KIMBLE_GLASS)       # no scenario
        with pytest.raises(ValueError):
            CapillaryPlatform(config=KIMBLE_GLASS, scenario="K9")

    def test_fused_silica_takes_no_scenario(self):
        with pytest.raises(ValueError):
            CapillaryPlatform(config=FUSED_SILICA, scenario="K1")

    def test_bad_config_rejected(self):
        with pytest.raises(ValueError):
            CapillaryPlatform(config="titanium")


class TestNoPressureQualificationLeaks:
    def test_glass_is_never_methane_rated(self):
        for sc in ("K1", "K2"):
            assert CapillaryPlatform(config=KIMBLE_GLASS, scenario=sc).methane_pressure_rated is False

    def test_silica_platform_reports_no_pressure_qualification(self):
        # pressure boundary is BLOCKED repo-wide; the platform must not imply otherwise
        assert CapillaryPlatform(config=FUSED_SILICA).methane_pressure_rated is False

    def test_p712_catalog_rating_does_not_qualify_the_system(self):
        assert P712.pressure_rating_bar == 69.0            # catalog spec recorded
        assert P712.methane_pressure_qualified_for_system is False   # but never a system qualification


class TestFluidicsMatchesECRHandCalc:
    @pytest.mark.parametrize("scenario,id_mm,expect_uL", [
        ("K1", 1.5, 176.7), ("K1", 1.8, 254.5),
        ("K2", 1.1, 95.0), ("K2", 1.4, 153.9),
    ])
    def test_volume_matches_ecr_section7A(self, scenario, id_mm, expect_uL):
        # V = π D² L / 4 at L = 100 mm
        d = id_mm * 1e-3
        v_uL = math.pi * d * d / 4 * 0.1 * 1e9
        assert v_uL == pytest.approx(expect_uL, abs=0.3)

    def test_scenario_fluidics_spans_the_id_range(self):
        p = CapillaryPlatform(config=KIMBLE_GLASS, scenario="K1")
        r = rf.scenario_fluidics(p, Q_l_ul_min=5.0)
        ends = r["A_to_E_by_id_end"]
        assert set(ends) == {"id_min", "id_max"}   # both ends, ambiguity carried through
        assert ends["id_min"]["volume_uL"] == pytest.approx(176.7, abs=0.3)
        assert ends["id_max"]["volume_uL"] == pytest.approx(254.5, abs=0.3)

    def test_dP_is_labelled_reference_only(self):
        p = CapillaryPlatform(config=KIMBLE_GLASS, scenario="K2")
        r = rf.scenario_fluidics(p)
        assert "REFERENCE ONLY" in r["A_to_E_by_id_end"]["id_min"]["_note_dP"]

    def test_tee_expansion_ratio_is_geometric(self):
        # 0.50 mm Tee → 1.5 mm capillary: area ratio = (1.5/0.5)^2 = 9
        p = CapillaryPlatform(config=KIMBLE_GLASS, scenario="K1")
        r = rf.scenario_fluidics(p)
        assert r["F_tee_expansion_by_id_end"]["id_min"]["area_ratio_cap_over_tee"] == pytest.approx(9.0, rel=1e-6)

    def test_dead_volume_flags_unknown_adapter(self):
        d = rf.dead_volume(adapter_uL=None)
        assert d["tee_swept_uL"] == 2.9
        assert d["total_uL"] is None   # cannot state total until the adapter is confirmed (ECR §5,§7H)
        d2 = rf.dead_volume(adapter_uL=1.1)
        assert d2["total_uL"] == pytest.approx(4.0)


class TestSelectedManufacturerGeometry:
    def test_selected_is_manufacturer_k1_with_2p05_midpoint(self):
        from mh100.cad.revb_capillary import (
            CAD_REFERENCE_OD_MM, SELECTED_SCENARIO, selected_glass_platform,
        )
        assert SELECTED_SCENARIO == "K1"
        assert CAD_REFERENCE_OD_MM == 2.05      # DWK manufacturer OD midpoint
        p = selected_glass_platform()
        assert p.od_range_mm == (1.9, 2.2)      # manufacturer, supersedes the 1.4 mm estimate


class TestCustomStageSizing:
    def test_cap500_removed_and_od_range_swept(self):
        from mh100.cad import revb_cartridge as rc
        from mh100.cad.revb_capillary import selected_glass_platform
        s = rc.custom_stage_sizing(selected_glass_platform())
        assert "REMOVED" in s["cap500_constraint"]
        assert set(s["od_tolerance_sweep"]) == {"od_min", "od_mid", "od_max"}
        assert s["od_tolerance_sweep"]["od_mid"]["od_mm"] == 2.05

    def test_retained_optical_requirements_hold_across_range(self):
        # objective working distance / FOV are retained even without CAP500 (ECR §1)
        from mh100.cad import revb_cartridge as rc
        from mh100.cad.revb_capillary import selected_glass_platform
        s = rc.custom_stage_sizing(selected_glass_platform())
        assert s["retained_requirements"]["objective_front_lens_clearance_ok_across_range"] is True
        assert s["retained_requirements"]["observation_window_spans_od_across_range"] is True

    def test_custom_stage_needs_a_bigger_groove_than_silica(self):
        from mh100.cad import revb_cartridge as rc
        from mh100.cad.revb_capillary import selected_glass_platform
        s = rc.custom_stage_sizing(selected_glass_platform())
        assert s["custom_stage_implications"]["groove_width_growth_vs_silica_mm"] > 1.0


class TestCotsConnectionIsIllustrative:
    def test_cots_transition_is_purchase_not_fabricated(self):
        from mh100.cad import v0_classification as C
        cls, why, *_ = C.TABLE["cots_connection_transition"]
        assert cls == C.PURCHASE                       # COTS, never fabricated here
        assert C.print_category("cots_connection_transition") != C.PRINT_ONLY  # not printed

    def test_cots_transition_part_is_present_and_flagged(self):
        from mh100.cad.parameters import Params
        from mh100.cad import capillary
        parts = {x.name: x for x in capillary.build(Params())}
        cots = parts["cots_connection_transition"]
        assert cots.provisional is True
        assert "ILLUSTRATIVE" in cots.notes and "not pressure-qualified" in cots.notes.lower()


class TestThermalStage:
    def test_hot_side_heat_rejection_is_computed_explicitly(self):
        from mh100.calculations import revb_thermal as rt
        r = rt.stage_thermal()
        hot = r["hot_side_heat_rejection"]
        assert hot["feasible"] is True
        assert hot["Qh_W"] > 0
        # Qh must exceed Qc (hot side also carries the electrical power) and have a sink verdict
        assert hot["Qh_W"] > hot["Qc_W"]
        assert hot["required_sink_resistance_K_per_W"] > 0
        assert hot["verdict"]

    def test_glass_wall_is_the_dominant_new_resistance(self):
        from mh100.calculations import revb_thermal as rt
        # a thicker/narrower-bore wall raises resistance
        r_thin = rt.glass_wall_resistance(od_mm=2.05, id_mm=1.85, wrap_frac=0.33)
        r_thick = rt.glass_wall_resistance(od_mm=2.05, id_mm=1.65, wrap_frac=0.33)
        assert r_thick > r_thin > 0

    def test_tec_point_feasible_and_verified_vs_assumed_separated(self):
        from mh100.calculations import revb_thermal as rt
        r = rt.stage_thermal()
        assert r["tec_operating_point"]["feasible"] is True
        assert r["tec_operating_point"]["I_over_Imax"] <= 1.0
        iv = r["inputs_assumed_vs_verified"]
        assert "VERIFIED" in iv and "ASSUMED" in iv


class TestStageGeometry:
    def test_stage_builds_all_valid_solids(self):
        from mh100.cad.revb_stage import build_stage
        parts = build_stage()
        assert len(parts) == 22
        for x in parts:
            assert x.volume > 0

    def test_stage_has_the_hot_side_rejection_path_and_glass_tube(self):
        from mh100.cad.revb_stage import build_stage
        names = {x.name for x in build_stage()}
        assert {"glass_capillary", "cold_rail", "tec_module", "hot_spreader", "heat_sink"} <= names
        assert "tee_junction" in names and "cots_connection_transition" in names

    def test_stage_od_is_parametric(self):
        from mh100.cad.revb_stage import build_stage
        p19 = {x.name: x for x in build_stage(od_mm=1.9)}
        p22 = {x.name: x for x in build_stage(od_mm=2.2)}
        # a bigger tube means a bigger capillary solid
        assert p22["glass_capillary"].volume > p19["glass_capillary"].volume
