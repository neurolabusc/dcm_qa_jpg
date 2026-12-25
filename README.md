## About

Synthetic JPEG Lossless (`1.2.840.10008.1.2.4.70`, SOF3) DICOMs for dcm2niix [issue 1054](https://github.com/rordenlab/dcm2niix/issues/1054). The JPEG component identifier `Ci` may be any value 0..255 (ITU-T T.81 B.2.2), but the SOF3 decoder in `jpg_0XC3_helper.h` used it as an array index, writing out of bounds when `Ci` > number of components.

`In/` was written by `make_sof3_cid_repro.py` (Python 3 standard library only), copied verbatim from the issue (do not tidy it):

```
python3 make_sof3_cid_repro.py In 0 1 87 255
```

Each `In/cid<N>/image.dcm` is a 32×32 16-bit gradient; the files differ only in the SOF3 `Ci` byte and matching SOS `Cs` byte, so all `Ref/` images are identical and match `In/expected_pixels.txt`. The files share UIDs, so `batch.sh` converts each folder separately. Libjpeg-turbo labels RGB components 82, 71, 66 ('R','G','B'); 16-bit monochrome files with `Ci = 87` have been seen in the wild.

Unpatched dcm2niix (v1.0.20260416 to v1.0.20261024) overflows the heap on `cid87` and `cid255`; optimized builds may still pass by luck, so also test with an AddressSanitizer build (`make sanitize`).

The synthetic files are valid: DCMTK 3.7.0 (`dcmdjpeg`), GDCM 3.2.7 (`gdcmconv --raw`), libjpeg-turbo 3.2.0 (`djpeg` on the extracted codestream) and libdicom all read them, and every decoder reproduces `expected_pixels.txt` exactly.

## DCMTK and GDCM cases

`make_tool_cases.sh` recompresses two [dcm_qa_xa30](https://github.com/neurolabusc/dcm_qa_xa30) series (8-bit RGB DWI `14`, two-file 12-bit field map `8`; baseline JPEG reduces it to 8-bit) with DCMTK 3.7.0 and GDCM 3.2.7. Except the controls, each breaks dcm2niix v1.0.20261024, though DCMTK and GDCM decode them:

- `gdcm_lossless_rgb` — `gdcmconv -J`: GDCM labels lossless RGB components 'R','G','B' (82, 71, 66), the issue 1054 overflow.
- `dcmtk_lossless_rgb` (`dcmcjpeg +e1`, component IDs 0, 1, 2) and `dcmtk_baseline_rgb` (`dcmcjpeg +eb`, `YBR_FULL_422`) — RGB controls that already convert.
- `dcmtk_baseline_fmap` — `dcmcjpeg +eb`: echo 1 is decoded with the frame offsets of echo 2, which is read last, so it fails. RLE, JPEG-LS and JPEG 2000 fail the same way, while lossless JPEG survives because its decoder scans for markers. Each file converts on its own.
- `dcmtk_extended_rgb`, `dcmtk_extended_fmap` — `dcmcjpeg +ee`: Extended JPEG (Process 2+4, `1.2.840.10008.1.2.4.51`), 8-bit and 12-bit; not decoded.
- `dcmtk_fragments_fmap` — `dcmcjpeg +e1 +fs 4 -ot`: several fragments per frame, empty Basic Offset Table; not supported.

`Ref/` for these was made by decompressing with `dcmdjpeg` and converting with dcm2niix. Sidecars match those of the compressed files. The lossy baseline and extended images instead hold dcm2niix's own (nanojpeg) decode, which differs from DCMTK's: ±1 for 12-bit and 8-bit grayscale, up to 20 for 4:2:2 RGB chroma upsampling. TurboJPEG builds may differ the same way. Rerunning `make_tool_cases.sh` gives the lossy cases new SOP Instance UIDs; pixels and `Ref/` are unchanged.

## Historical SOF3 encodings

DICOM JPEG Lossless (.57 and .70) is still found in scanner and PACS archives. Some early encoders overflowed predictor 6 on signed 16-bit data or wrote extra bits for a category-16 difference. Other files carry arbitrary component labels or values in unused scan fields. The decoder must validate the Huffman table indices it uses, the scan component count, and the sample precision. A lossless scan uses only a DC Huffman table, so ignoring its unused AC selector preserves readable images without weakening those checks. [ITU-T T.81, Annexes B and H](https://www.w3.org/Graphics/JPEG/itu-t81.pdf) · [DCMTK workarounds](https://support.dcmtk.org/docs/dcmdjpeg.html) · [dcm2niix PR #1068](https://github.com/rordenlab/dcm2niix/pull/1068)

`In/unused_ac` is a copy of the issue 1054 synthetic `cid1` image with only its unused AC selector set to 15. It shares the original pixel and sidecar references.

`In/predictor6_pt3` is a synthetic 32×32 signed 16-bit image (multiples of 8, some negative) from DCMTK 3.7.0 `dcmcjpeg +el +sv 6 +pt 3`; `Ref/` is the conversion of the uncompressed source, which `dcmdjpeg` and GDCM reproduce exactly. It covers the point transform ([issue 977](https://github.com/rordenlab/dcm2niix/issues/977)), which v1.0.20261219 gets wrong; its point-transformed values are too small to exercise unsigned neighbours (`SignedShortLosslessBug` and `wsi_frames` `c3_sv6` do).

Six historical fixtures come from [GDCMData, maintained by Mathieu Malaterre and the GDCM contributors](https://github.com/malaterre/GDCMData/tree/9b38ac7a8baee4e943505ab3c56fb7d19d54754f). Run `python3 check_legacy.py --fetch` once with dcm2niix on PATH. It verifies the downloads and caches them in `.gdcmdata/` for subsequent offline `batch.sh` runs. An existing GDCMData checkout can be selected with `GDCM_DATA=/path/to/gdcmdata`; when set, it must exist (a missing mount fails `batch.sh` instead of skipping). Only checksums are distributed here. [GDCM data credits](https://www.creatis.insa-lyon.fr/software/public/Gdcm/Credits.html)

| Upstream DICOM | Reference pixels |
|---|---|
| `SignedShortLosslessBug.dcm` | Signed 16-bit .57, predictor 6, written by an encoder that overflowed. DCMTK 3.7.0 `dcmdjpeg` and GDCM 3.2.7 `gdcmconv --raw` agree; the T.81 decode is noise. Only `dcmdjpeg +w6` recovers the image, by a rule that corrupts valid predictor 5-7 files (dcm2niix v1.0.20251014 to v1.0.20261219 did the same). |
| `MITRA_CORNELL.dcm` | 16-bit .70. DCMTK 3.7.0 `dcmdjpeg +wc`. The current planar decode error with empty output is an expected failure. A successful decode must match the reference. |
| `JPEGLosslessSeNonZero.dcm` | Nonstandard lossless scan parameters. GDCM 3.2.7 `gdcmconv --raw`. |
| `JPEGLosslessYBR_FULL_422.dcm` | Lossless color with YBR_FULL_422. GDCM 3.2.7 `gdcmconv --raw`. |
| `gdcm-JPEG-LossLess3a.dcm` | eFilm 12-bit .70 CT, rescale slope 1.0002441. Pixel data lacks its sequence delimiter: DCMTK 3.7.0 rejects the file. GDCM 3.2.7 `gdcmconv --raw`. |
| `gdcm-JPEG-LossLessThoravision.dcm` | eFilm 15-bit .70 CR, 1876×2076. GDCM 3.2.7 `gdcmconv --raw`, identical to DCMTK 3.7.0 `dcmdjpeg`. |

References are the SHA-256 of the little-endian NIfTI voxel bytes plus the NIfTI datatype, `scl_slope` and `scl_inter` (the bytes alone do not fix signedness or scaling), after converting each independently decompressed image with `-g i --big-endian n -b n -z n -l o -s y`.

## Running

Run `batch.sh` (`exenam=/path/dcm2niix ./batch.sh` for a specific build). It converts each `In/` folder to `Out/`, continues past failed conversions, and diffs against `Ref/`. Fixed in dcm2niix `development` after v1.0.20261024, where everything passes, also under AddressSanitizer (`make sanitize`). On v1.0.20261024 the extended, fragments and `dcmtk_baseline_fmap` echo 1 outputs are missing, and AddressSanitizer aborts on `cid87`, `cid255` and `gdcm_lossless_rgb`. TurboJPEG builds still reject 12-bit extended.
