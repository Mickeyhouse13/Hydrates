"""Coupon arithmetic is independent of the physical printer; no false acceptance."""
from scripts.analyze_coupon_measurements import EXPECTED, evaluate

def fake_rows():
    return [
        {"feature_id":k,"nominal_mm":str(v),
         "measurement_1_mm":str(v),
         "measurement_2_mm":str(v),
         "measurement_3_mm":str(v),
         "resolution_mm":"0.01"}
        for k,v in EXPECTED.items()
    ]

def test_nominal_ideal_numbers_still_require_external_review():
    result=evaluate(fake_rows())
    assert result["measurement_completeness"]
    assert all(x["bias_mm"]==0 for x in result["results"])
    assert result["dimensional_acceptance"]=="ENGINEERING REVIEW REQUIRED"
    assert not result["v0_approved_for_physical_printing"]
    assert not result["pressure_safe"]

def test_missing_one_reading_fails_completeness():
    rows=fake_rows()
    rows[0]["measurement_3_mm"]=""
    result=evaluate(rows)
    assert not result["measurement_completeness"] and result["errors"]

def test_missing_resolution_rejected():
    rows=fake_rows()
    rows[-1]["resolution_mm"]=""
    result=evaluate(rows)
    assert result["errors"]
