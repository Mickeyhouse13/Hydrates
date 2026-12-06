# Cold block with 1.2 mm sensor bore (replaces the 2.5 mm bore)

- cold_block_revb_CU: thermistor bore changed from 2.5 mm to 1.2 mm diameter. Depth 18.1 mm and the 0.6 mm copper wall to the capillary groove are unchanged. Entry from the +X face.
- mp2444_thermistor_REF: reference model of the MP-2444 as drawn by TE Technology: probe 0.89 mm dia x 6.35 mm long, seated at the bore bottom, with a simplified 0.4 mm lead bundle running out the +X face.
- Generated from scripts/build_kimble_stack_revb.py functions on origin/work/custom-linkam-interface-reconciliation with `thermistor_d = 1.2` in src/mh100/cad/kimble_stack.py. Only these two parts were regenerated; the full build needs the owner's PlatformV5 STL, which is not in the repo.
- main_body_all_other_parts.stl one folder up now uses these two parts.
- Not changed on the source branch: its stored revb_report.json and test_thermistor_beside_capillary still assume 2.5 mm until the full build is rerun there.
- Source of the probe dimensions: docs/revb/controller_and_thermistor_specs.md. Measure the real probe before machining.
