"""analyysi_e3_e6.py:n mutaatiotestit. Mutantti on tapettu oikeasta syystä vain,
jos odotettu testi kaatuu väitteeseen (FAIL), ei poikkeukseen.

Ajo:
    cd E:\\HBase\\skr-haku-20261016\\pilotti
    python -B tests_analyysi\\mutaatiot.py
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "analyysi_e3_e6.py"

MUTANTS = [
    ("leikkaus -> unioni", "common = sorted(set(prev) & set(cur))", "common = sorted(set(prev) | set(cur))", "test_gap_fill_is_not_revision"),
    ("MW->kWh pois", "* KWH_PER_MWH", "* 1", "test_subhourly_mw_to_kwh"),
    ("kesken-portti pois", "final = today > PERIOD_END", "final = True", "test_interim_shows_counts_only"),
    ("sha-tarkistus pois", 'if hashlib.sha256(body).hexdigest() != stored["sha256"]:', "if False:", "test_raw_tamper_refused"),
    ("E5 kynnys pois", 'if rule == "different_if_b_changes" and st["b_nonzero"] < 10:', "if False:", "test_scenario_a_final"),
    ("kesäaika väärä kuukausi", "end = dt.datetime.combine(_last_sunday(ts.year, 10)", "end = dt.datetime.combine(_last_sunday(ts.year, 11)", "test_dst_boundaries_2026"),
    ("sama-sääntö aina tosi", "and 0.95 <= q1 and q3 <= 1.05)", "or True)", "test_wrong_ratio_fails_e3"),
    ("kvartiiliehto pois", "and 0.95 <= q1 and q3 <= 1.05)", ")", "test_quartiles_matter"),
    ("ei-ok ajot mukaan", 'if manifest.get("outcome") == "ok":', "if True:", "test_non_ok_run_skipped"),
    ("E3 vain E3a", 'out["E3"] = "osui" if all(v == "osui" for v in e3) else "ei osunut"',
     'out["E3"] = e3[1]', "test_wrong_ratio_fails_e3"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    src = SOURCE.read_text(encoding="utf-8")
    right = 0
    for desc, old, new, expected in MUTANTS:
        if src.count(old) != 1:
            print(json.dumps({"mutant": desc, "status": "setup_error"}, ensure_ascii=False))
            continue
        d = Path(tempfile.mkdtemp(prefix="analyysi-mutantti-"))
        try:
            shutil.copytree(ROOT / "tests_analyysi", d / "tests_analyysi", ignore=shutil.ignore_patterns("mutaatiot.py"))
            text = src.replace(old, new)
            compile(text, "mutantti", "exec")
            (d / "analyysi_e3_e6.py").write_text(text, encoding="utf-8")
            p = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests_analyysi"],
                               cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
        finally:
            shutil.rmtree(d, True)
        fails = set(re.findall(r"^FAIL: (\w+) ", p.stderr, re.M))
        errors = set(re.findall(r"^ERROR: (\w+) ", p.stderr, re.M))
        kind = "FAIL" if expected in fails else ("ERROR" if expected in errors else None)
        status = "survived" if p.returncode == 0 else "killed"
        right += status == "killed" and kind == "FAIL"
        print(json.dumps({"mutant": desc, "status": status, "expected": expected, "kind": kind,
                          "failed": sorted(fails | errors)}, ensure_ascii=False))
    print(json.dumps({"killed_right_reason": right, "total": len(MUTANTS)}))
    return 0 if right == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
