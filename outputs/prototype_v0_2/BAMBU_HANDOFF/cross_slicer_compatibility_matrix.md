# Cross-slicer compatibility matrix

**Every row below is NOT TESTED.** No slicer (Bambu Studio, OrcaSlicer, PrusaSlicer, Ultimaker Cura, or a resin slicer) is installed in this build environment, and none is reachable over its network egress allowlist (package registries and GitHub only). Per the owner's instruction ("If a slicer is unavailable, mark it NOT TESTED rather than PASS"), this matrix makes no compatibility claim for any slicer. The UNIVERSAL_STL files are standard binary STL (see UNIVERSAL_STL/README.md) and are expected to open in any mesh-capable slicer, but "expected to" is not a tested claim and must not be read as one.

To close this out: open each file in `UNIVERSAL_STL/` in the actual target slicer, confirm import, dimensions (compare to `per_part_mesh_and_dimension_report.json`), orientation, and a valid layer preview, then record the exact application+version tested in this matrix.

| Slicer | File | Status |
|---|---|---|
| Bambu Studio | base_V0.2.stl | NOT TESTED |
| Bambu Studio | enclosure_lid_V0.2.stl | NOT TESTED |
| Bambu Studio | enclosure_shell_V0.2.stl | NOT TESTED |
| Bambu Studio | end_bracket_inlet_V0.2.stl | NOT TESTED |
| Bambu Studio | end_bracket_outlet_V0.2.stl | NOT TESTED |
| Bambu Studio | lid_port_insert_50x_V0.2.stl | NOT TESTED |
| Bambu Studio | methane_feed_stub_V0.2.stl | NOT TESTED |
| Bambu Studio | outlet_stub_to_bpr_V0.2.stl | NOT TESTED |
| Bambu Studio | pressure_tap_stub_V0.2.stl | NOT TESTED |
| Bambu Studio | pt100_terminal_block_V0.2.stl | NOT TESTED |
| Bambu Studio | purge_inlet_V0.2.stl | NOT TESTED |
| Bambu Studio | purge_outlet_V0.2.stl | NOT TESTED |
| Bambu Studio | retaining_frame_V0.2.stl | NOT TESTED |
| Bambu Studio | tec_envelope_HP127_single_V0.2.stl | NOT TESTED |
| Bambu Studio | tec_terminal_block_V0.2.stl | NOT TESTED |
| Bambu Studio | water_feed_stub_V0.2.stl | NOT TESTED |
| OrcaSlicer | base_V0.2.stl | NOT TESTED |
| OrcaSlicer | enclosure_lid_V0.2.stl | NOT TESTED |
| OrcaSlicer | enclosure_shell_V0.2.stl | NOT TESTED |
| OrcaSlicer | end_bracket_inlet_V0.2.stl | NOT TESTED |
| OrcaSlicer | end_bracket_outlet_V0.2.stl | NOT TESTED |
| OrcaSlicer | lid_port_insert_50x_V0.2.stl | NOT TESTED |
| OrcaSlicer | methane_feed_stub_V0.2.stl | NOT TESTED |
| OrcaSlicer | outlet_stub_to_bpr_V0.2.stl | NOT TESTED |
| OrcaSlicer | pressure_tap_stub_V0.2.stl | NOT TESTED |
| OrcaSlicer | pt100_terminal_block_V0.2.stl | NOT TESTED |
| OrcaSlicer | purge_inlet_V0.2.stl | NOT TESTED |
| OrcaSlicer | purge_outlet_V0.2.stl | NOT TESTED |
| OrcaSlicer | retaining_frame_V0.2.stl | NOT TESTED |
| OrcaSlicer | tec_envelope_HP127_single_V0.2.stl | NOT TESTED |
| OrcaSlicer | tec_terminal_block_V0.2.stl | NOT TESTED |
| OrcaSlicer | water_feed_stub_V0.2.stl | NOT TESTED |
| PrusaSlicer | base_V0.2.stl | NOT TESTED |
| PrusaSlicer | enclosure_lid_V0.2.stl | NOT TESTED |
| PrusaSlicer | enclosure_shell_V0.2.stl | NOT TESTED |
| PrusaSlicer | end_bracket_inlet_V0.2.stl | NOT TESTED |
| PrusaSlicer | end_bracket_outlet_V0.2.stl | NOT TESTED |
| PrusaSlicer | lid_port_insert_50x_V0.2.stl | NOT TESTED |
| PrusaSlicer | methane_feed_stub_V0.2.stl | NOT TESTED |
| PrusaSlicer | outlet_stub_to_bpr_V0.2.stl | NOT TESTED |
| PrusaSlicer | pressure_tap_stub_V0.2.stl | NOT TESTED |
| PrusaSlicer | pt100_terminal_block_V0.2.stl | NOT TESTED |
| PrusaSlicer | purge_inlet_V0.2.stl | NOT TESTED |
| PrusaSlicer | purge_outlet_V0.2.stl | NOT TESTED |
| PrusaSlicer | retaining_frame_V0.2.stl | NOT TESTED |
| PrusaSlicer | tec_envelope_HP127_single_V0.2.stl | NOT TESTED |
| PrusaSlicer | tec_terminal_block_V0.2.stl | NOT TESTED |
| PrusaSlicer | water_feed_stub_V0.2.stl | NOT TESTED |
| Ultimaker Cura | base_V0.2.stl | NOT TESTED |
| Ultimaker Cura | enclosure_lid_V0.2.stl | NOT TESTED |
| Ultimaker Cura | enclosure_shell_V0.2.stl | NOT TESTED |
| Ultimaker Cura | end_bracket_inlet_V0.2.stl | NOT TESTED |
| Ultimaker Cura | end_bracket_outlet_V0.2.stl | NOT TESTED |
| Ultimaker Cura | lid_port_insert_50x_V0.2.stl | NOT TESTED |
| Ultimaker Cura | methane_feed_stub_V0.2.stl | NOT TESTED |
| Ultimaker Cura | outlet_stub_to_bpr_V0.2.stl | NOT TESTED |
| Ultimaker Cura | pressure_tap_stub_V0.2.stl | NOT TESTED |
| Ultimaker Cura | pt100_terminal_block_V0.2.stl | NOT TESTED |
| Ultimaker Cura | purge_inlet_V0.2.stl | NOT TESTED |
| Ultimaker Cura | purge_outlet_V0.2.stl | NOT TESTED |
| Ultimaker Cura | retaining_frame_V0.2.stl | NOT TESTED |
| Ultimaker Cura | tec_envelope_HP127_single_V0.2.stl | NOT TESTED |
| Ultimaker Cura | tec_terminal_block_V0.2.stl | NOT TESTED |
| Ultimaker Cura | water_feed_stub_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | base_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | enclosure_lid_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | enclosure_shell_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | end_bracket_inlet_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | end_bracket_outlet_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | lid_port_insert_50x_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | methane_feed_stub_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | outlet_stub_to_bpr_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | pressure_tap_stub_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | pt100_terminal_block_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | purge_inlet_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | purge_outlet_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | retaining_frame_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | tec_envelope_HP127_single_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | tec_terminal_block_V0.2.stl | NOT TESTED |
| Generic resin slicer (e.g. Chitubox/Lychee) | water_feed_stub_V0.2.stl | NOT TESTED |
