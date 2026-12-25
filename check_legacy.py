"""Check historical GDCMData SOF3 images against independent pixel references."""

import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from urllib.request import urlopen


SOURCE = "https://raw.githubusercontent.com/malaterre/GDCMData/9b38ac7a8baee4e943505ab3c56fb7d19d54754f/"
CACHE = Path(__file__).resolve().parent / ".gdcmdata"
# SHA-256 of the source DICOM and of the little-endian reference voxel array, then the reference
# NIfTI datatype, scl_slope and scl_inter: the voxel bytes alone do not fix signedness or scaling.
CASES = {
    "SignedShortLosslessBug": (
        "ca326514457dfbf21c3ed9f2046e4f52d5d0e8f0beecd2ecc1c06cb12407a907",
        "2f499c6bd04fa8e5c72c0f9ef75bfb4b2d5b62883f83f78320314b0c8a8718e2", 4, 1.0, -1024.0),
    "MITRA_CORNELL": (
        "43e42d00a1f91785760a60c6ae093dd1879ce05cba68091e41e34747b814f51f",
        "2ba62888fadd472c690a284d3f5fd610f111240e000abdcc5155eff5a0c2b34b", 512, 1.0, 0.0),
    "JPEGLosslessSeNonZero": (
        "ebc4c79229f80a282e181cd05eda436287c89cdec9e66a765e06b278164aa6b7",
        "5f3770c9432d0ebd6e72dbaf05ac30e06514f56f5e09defc23726189354b9d85", 4, 1.0, 0.0),
    "JPEGLosslessYBR_FULL_422": (
        "60eeb235fe980e8dc8310e280819659fb71656592c12c5fe1307233aea20adab",
        "e211d96df0c75c9eb98489797f48bd9c976bade6c93f1d9f47da60571855f94b", 128, 1.0, 0.0),
    "gdcm-JPEG-LossLess3a": (
        "356d7d692f62eb159245d30be7cd480579a29a84769dce6d99e64026bde3aa9d",
        "a370d785476161d54a7a3fa1a9a21d13e63f6a494ff979798686313ad850e4a6", 4, 1.000244140625, -1024.0),
    "gdcm-JPEG-LossLessThoravision": (
        "9746a02952839501f0d8a657ee8935898f059cee528aa801fa3c94d4da90b3d7",
        "8f8fb6d11441d10ae9ad5b76dc17ed357f822e8fdc8a7f338fe295d6c477153c", 4, 1.0, 0.0),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="download missing DICOMs from GDCMData")
    parser.add_argument("--data", type=Path, default=os.environ.get("GDCM_DATA") or CACHE)
    parser.add_argument("--converter", default=os.environ.get("exenam", "dcm2niix"))
    args = parser.parse_args()
    for name, (source_hash, pixel_hash, datatype, slope, inter) in CASES.items():
        path = args.data / (name + ".dcm")
        if not path.exists() and args.fetch:
            path.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(SOURCE + path.name, timeout=30) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != source_hash:
                raise SystemExit(f"{name}: download checksum mismatch")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                tmp.write(data)
            os.replace(tmp.name, path)
        if not path.is_file():
            raise SystemExit(f"Missing {path}. Run check_legacy.py --fetch.")
        if hashlib.sha256(path.read_bytes()).hexdigest() != source_hash:
            raise SystemExit(f"{name}: input checksum mismatch")

        with tempfile.TemporaryDirectory() as out:
            run = subprocess.run(
                [args.converter, "-g", "i", "--big-endian", "n", "-b", "n", "-z", "n",
                 "-l", "o", "-s", "y", "-f", "grid", "-o", out, path],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if (name == "MITRA_CORNELL" and run.returncode == 1
                    and "decode_JPEG_SOF_0XC3: Decode planar failed" in run.stdout
                    and not any(Path(out).iterdir())):
                print(f"XFAIL {name}: known Cornell entropy-coding failure")
                continue
            if run.returncode:
                raise SystemExit(f"{name}: conversion failed ({run.returncode})\n{run.stdout}")
            files = sorted(p.name for p in Path(out).iterdir())
            if files != ["grid.nii"]:
                raise SystemExit(f"{name}: unexpected outputs {files}")
            nifti = (Path(out) / "grid.nii").read_bytes()
            offset = int(struct.unpack_from("<f", nifti, 108)[0])
            if hashlib.sha256(nifti[offset:]).hexdigest() != pixel_hash:
                raise SystemExit(f"{name}: voxel checksum mismatch")
            got = (struct.unpack_from("<h", nifti, 70)[0],) + struct.unpack_from("<ff", nifti, 112)
            if got != (datatype, slope, inter):
                raise SystemExit(f"{name}: datatype/scl_slope/scl_inter {got} != {(datatype, slope, inter)}")
            print(f"PASS {name}")


if __name__ == "__main__":
    main()
