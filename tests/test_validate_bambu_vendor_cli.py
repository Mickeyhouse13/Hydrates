"""Bambu native G-code archive smoke parser tests. No safety claims."""
import zipfile
from scripts.validate_bambu_vendor_cli import count_xy_extrusions, verify_sliced_archive

def test_identifies_xy_extrusion_but_not_priming():
    assert count_xy_extrusions(";G1 X4 Y4 E1\nG1 E1\nG1 X3 Y4 E0.2\nG1 Z0.4\n")==1

def test_zip_archive_gcode_entries_are_validated(tmp_path):
    p=tmp_path/"real_slicer_mock.zip"
    with zipfile.ZipFile(p,"w") as f:
        f.writestr("Metadata/plate_1.gcode","G1 X1 Y1 E0.1\nG1 X2 Y2 E0.2\n")
    moves,names=verify_sliced_archive(p)
    assert moves==2 and len(names)==1

def test_empty_archive_is_not_slicing_pass(tmp_path):
    p=tmp_path/"empty.zip"
    with zipfile.ZipFile(p,"w") as f:
        f.writestr("Metadata/config.txt","placeholder")
    assert verify_sliced_archive(p)==(0,[])
