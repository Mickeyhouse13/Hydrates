# KIMBLE Rev B stack - grouped STLs
Source: origin/work/custom-linkam-interface-reconciliation, outputs/kimble_stack_revb/stl (same assembly coordinates, so files overlay).

- connector_sleeve_inlet / _outlet: separate
- humidity_purge_lid: lid_PRINT + foam gasket + fused-silica window + 4 lid standoffs
- capillary: separate
- main_body_all_other_parts (merged): clamp_bar_1, clamp_bar_2, cold_block_revb_CU, keeper_CU, marlow_tr060_6_5_40_01LS_REF, mp2444_thermistor_REF, peek_pad_1, peek_pad_2, peek_pad_3, peek_pad_4, platform_insert_reinforcement_modifier, platform_v5_si001_PRINT, shim_stainless, spring_1, spring_2, spring_3, spring_4, stop_column_1, stop_column_2, stop_column_3, stop_column_4, washer_1, washer_2, washer_3, washer_4, water_block_40x80x12_REF, water_block_nozzles_REF

NOTE: reference/purchased parts (TEC, water block, springs...) are merged in as geometry only; not a print plate.

## Updates
- Cold block and MP-2444 reference model regenerated with a 1.2 mm sensor bore: see sensor_bore_1p2mm/. main_body_all_other_parts.stl already uses them.
- Not watertight as one piece: main_body_all_other_parts.stl is 25 overlapping parts (water block and nozzles excluded; they are in fit_check_aluminium/) concatenated for viewing, not a print mesh.
- aluminium parts: fit_check_aluminium/. Print-ready parts: print_ready_standalone/. BOM: bom.csv.
