# MH-100 V0.2 GitHub Bambu Studio preparation

Source: review/tubing-humidity-reconcile. Built against source commit 0d9e42f2b3c28cf1b21807e89699a151a4e1e30d.
Original geometry is copied byte-for-byte from outputs/prototype_v0_2. All 58 original source hashes are verified before packing.

This is a GEOMETRY-ONLY, NONPRESSURIZED FIT-CHECK. The generic 3MF files are UNSLICED scenes, not proprietary Bambu projects, filament profiles or G-code. Choose your actual Bambu printer model before slicing. The 180-mm group is intended for nominal A1 mini beds, the 256-mm group for nominal A1/P1/X1 beds. Physical printability depends on actual printable zones, nozzle, material, supports and slicer preview.

Start with CALIBRATION_COUPON, then import one 3MF OR STL plate at a time. Confirm millimeter scale, all contours, separate objects, nozzle-specific thin features, supports, brims and the layer-by-layer preview in Bambu Studio. Record results in BAMBU_SLICER_INSPECTION_LOG.csv. All remain NOT TESTED until an actual inspection is recorded. No G-code is provided.

Never pressure-test, flow methane, power TECs, apply clamp preload or use printed dummies as functional parts. The V0 retaining frame is NONRETENTIVE and cannot secure the real optical glass. The sub-0.5 mm silica capillary groove cannot be validated by an ordinary 0.4 mm FDM nozzle.

The V0 printer-specific release remains FAIL until real slicing is confirmed; V1 functional qualification remains FAIL regardless of print quality.
