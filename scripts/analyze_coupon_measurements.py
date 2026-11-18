#!/usr/bin/env python3
"""Analyze MH-100 V0 physical coupon measurements without declaring print approval."""
import argparse
import csv
import json
import statistics
from pathlib import Path

EXPECTED = {
    "length":80., "width":32., "thickness":4.,
    "hole_1":1.6, "hole_2":2., "hole_3":2.4,
    "hole_4":3., "hole_5":4.,
    "slot_1":0.8, "slot_2":1.2, "slot_3":1.6,
}
MEASUREMENTS = ("measurement_1_mm","measurement_2_mm","measurement_3_mm")

def evaluate(rows):
    errors=[]
    by_id={r.get("feature_id"):r for r in rows}
    if len(rows)!=len(EXPECTED) or set(by_id)!=set(EXPECTED):
        errors.append("Measurement feature IDs must exactly match all 11 prescribed coupon features")
    results=[]
    for name,nominal in EXPECTED.items():
        row=by_id.get(name,{})
        try:
            if float(row.get("nominal_mm"))!=nominal:
                raise ValueError("Nominal mismatch")
            values=[float(row[k]) for k in MEASUREMENTS]
            if any(x<=0 for x in values):
                raise ValueError("Nonpositive measurement")
            resolution=float(row.get("resolution_mm"))
            if resolution<=0:
                raise ValueError("Missing valid measurement tool resolution")
            mean=statistics.mean(values)
            result={
                "feature_id":name, "nominal_mm":nominal, "measurements_mm":values,
                "measured_mean_mm":round(mean,5), "bias_mm":round(mean-nominal,5),
                "deviation_percent":round((mean-nominal)/nominal*100,4),
                "range_mm":round(max(values)-min(values),5),
                "sample_stdev_mm":round(statistics.stdev(values),5),
                "instrument_resolution_mm":resolution,
            }
            results.append(result)
        except (TypeError,ValueError,KeyError) as exc:
            errors.append(f"{name}: incomplete/invalid measurements: {exc}")
    return {
        "measurement_completeness":len(results)==len(EXPECTED) and not errors,
        "results":results, "errors":errors,
        "dimensional_acceptance":"ENGINEERING REVIEW REQUIRED",
        "v0_approved_for_physical_printing":False,
        "pressure_safe":False,
        "note":"Deviations are measurements, not tolerance decisions. This script never grants any fabrication or pressure approval."
    }

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input_csv",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    with args.input_csv.open(newline="",encoding="utf-8") as f:
        data=evaluate(list(csv.DictReader(f)))
    text=json.dumps(data,indent=2)+"\n"
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(text)
    print(text)
    return 1 if data["errors"] else 0

if __name__=="__main__":
    raise SystemExit(main())
