# FAA source copies for the autopilot and trim trace

The documents `../autopilot_trim_trace.md` cites, kept here so that a cited paragraph can be read
without the network. All are United States government works, fetched on 2026-12-28. Paid
standards (ASTM, RTCA, SAE) are cited in the trace and not kept here.

| File | What it is | Fetched from | SHA-256 of this file |
|---|---|---|---|
| `14CFR_2016_23.1329.pdf` | 14 CFR 23.1329 (and 23.1335 on its second page), 1-1-16 edition | `https://www.govinfo.gov/content/pkg/CFR-2016-title14-vol1/pdf/CFR-2016-title14-vol1-sec23-1329.pdf` | `2d080072e33458ba243137b31d2ad2260d828746fee4cf3067126e0ead941146` |
| `14CFR_2016_23.677.pdf` | 14 CFR 23.677, 1-1-16 edition | the same path, `...-sec23-677.pdf` | `03bc2d3f50a7f9b2be6abaec4043e82042c2f0708c8b3172facdc09fc3655052` |
| `14CFR_2016_23.672.pdf` | 14 CFR 23.672, 1-1-16 edition | the same path, `...-sec23-672.pdf` | `6118566861b82cc2d345131d5b97dc3c11a3dd7704a819e915d00c3393a094ea` |
| `14CFR_2016_23.1322.pdf` | 14 CFR 23.1322, 1-1-16 edition | the same path, `...-sec23-1322.pdf` | `48ff7da71f7e2dda33b3021c3ca7503e699f22120109864d0ff6c9b527ed8d7e` |
| `14CFR_current_sections.txt` | 14 CFR 23.2300, 23.2500, 23.2510, 23.2540, 23.2600, 23.2605, 23.2615 and 25.1329 as of 2026-12-01, tags stripped | `https://www.ecfr.gov/api/versioner/v1/full/2026-12-01/title-14.xml?part=<part>&section=<section>` | `795f1e1e74601cd1ace6f6828aa8fec4cc2ce1691cea03e39e07e9452cb29086` |
| `AC_23-17C.pdf` | AC 23-17C, 2011-11-17, whole | `https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_23-17C.pdf` | `b5b1e2a0a4c62a507593bfa71b70c35c0786e7a445b966f1cdb1741182f9eb4a` |
| `AC_23.1309-1E.pdf` | AC 23.1309-1E, 2011-11-17, whole | `https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC%2023.1309-1E.pdf` | `ce34cd89e579e0dd60471811bc758e52c4a5705c5111fc8bdb521846daa01bd1` |
| `AC_23-8C_excerpt.pdf` | AC 23-8C, 2011-11-16: PDF pages 1 and 124-126 (printed pages 111-113, section 23.677) | `https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_23-8C.pdf`; the whole file's SHA-256 is `2442f2c3f3da768721456e0b0745f27f4e12b0894eb649a6cce88792784e9c37` (16,046,930 bytes) | `47241978f68b5c367f1b7c64e1133fd7ea1e9aeb07ebab19aa297fc513f77861` |
| `AC_25.1329-1C_Chg2_excerpt.pdf` | AC 25.1329-1C with Change 2: PDF pages 1, 34-37, 41-42, 44-45, 47-49, 61, 82-83, 96-98, 104 and 108 | `https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_25.1329-1C_CHG2.pdf`; the whole file's SHA-256 is `d1122e89d61663cc44456dd1ebff460127469027d8d667b0fd695bc8436357e0` (6,645,674 bytes) | `e40ffb44f9ca395ef217f6984e1f5cd3ed27299377ad3c60e0a8cec27f92cd8f` |
| `FR_2026-23525_part23_moc.txt` | FR Doc 2026-23525, 91 FR 74070 (2026-11-18), accepted means of compliance for normal category airplanes, HTML stripped | `https://www.federalregister.gov/api/v1/documents/2026-23525.json`, then its `raw_text_url` | `b7f2e4a83c56e6c9a87fa9d72be62b77cb5c5bac6d143b4264d29c5e335cf57d` |

## How they were made

```sh
UA="Mozilla/5.0 (X11; Linux x86_64) Chrome/120"   # faa.gov refuses a bare client
curl -sL -A "$UA" -O https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_23-17C.pdf
# ... and the same for each URL above.

# The eCFR API requires a compressed response:
curl -s --compressed "https://www.ecfr.gov/api/versioner/v1/full/2026-12-01/title-14.xml?part=23&section=23.2300"

# The excerpts keep the cited pages, numbered as the whole PDF numbers them (1-based):
python3 - <<'EOF'
import pypdf
for src, out, pages in [
    ("AC_25.1329-1C_CHG2.pdf", "AC_25.1329-1C_Chg2_excerpt.pdf",
     [1, 34, 35, 36, 37, 41, 42, 44, 45, 47, 48, 49, 61, 82, 83, 96, 97, 98, 104, 108]),
    ("AC_23-8C.pdf", "AC_23-8C_excerpt.pdf", [1, 124, 125, 126]),
]:
    r, w = pypdf.PdfReader(src), pypdf.PdfWriter()
    for p in pages:
        w.add_page(r.pages[p - 1])
    w.compress_identical_objects()
    with open(out, "wb") as f:
        w.write(f)
EOF
```

To check a copy against the FAA's current file, fetch it again and compare its SHA-256 with the
table. A different hash means either the FAA has replaced the file or the copy is wrong; the
trace's source register then needs a new edition.
