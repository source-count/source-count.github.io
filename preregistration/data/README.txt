Captured data for the preregistered predictions E1-E6
=====================================================

Contains open data from Fingrid and Fingrid Datahub Oy (data.fingrid.fi),
licensed under CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
The API responses are stored exactly as they were received. The lines of the
observations file are records that the capture tool wrote from the published
values; they add capture times and identifiers.


sormenjalki-20261016-20261114.tar  (used for E3-E6)

  The 30 daily captures from 16 October to 14 November 2026: one manifest per
  capture (manifests/<day>/run_*.json) and the 240 API responses the manifests
  list (raw/<day>/<run>/*.json.gz). Each manifest gives the sha256 of every
  response, compressed and uncompressed. The E3-E6 output
  ../results/tulos-e3-e6.json gives the sha256 of every manifest.

  To rerun:
    tar -xf sormenjalki-20261016-20261114.tar
    python -I ../scripts/analyysi_e3_e6.py --data-root sormenjalki-20261016-20261114 --out tulos-e3-e6.json

  On Windows the output is byte for byte ../results/tulos-e3-e6.json.
  Elsewhere it differs only in line endings (LF instead of CRLF).


observations-142696.jsonl.gz  (used for E1-E2)

  The first 142,696 lines of the existing capture file: every line recorded
  before 15 November 2026 00:00 UTC.
  Uncompressed sha256:
    da26243051a1a17a71bca258f8e871582146b0a799743268653d2a274b3f1078
  The first 86,542 lines are the file as it was when the predictions were
  written. Their sha256, named in ENNUSTEET.md:
    2ec559af83a822fd0e5aa27c684adb8ac981be3c57f4083418cf71c5ac3fcd30

  To rerun:
    gunzip -k observations-142696.jsonl.gz
    python -I ../scripts/pilotti_talviaika.py observations-142696.jsonl 142696 tulos.json 2026-10-16

  The output equals ../results/tulos-e1-e2-talviaika.json except for the
  field "tiedosto", which holds the input path.
