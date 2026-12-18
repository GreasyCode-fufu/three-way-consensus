from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests._temp import temp_directory
from three_way_consensus.core import CLASSES, MASK_ORDER


ROOT = Path(__file__).resolve().parents[1]


def run_cli(args: list[str]) -> tuple[int, str, str]:
    with temp_directory() as log_dir:
        stdout_path = log_dir / "stdout.txt"
        stderr_path = log_dir / "stderr.txt"
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        with stdout_path.open("wb") as stdout_handle, stderr_path.open("wb") as stderr_handle:
            proc = subprocess.run(
                [sys.executable, "-m", "three_way_consensus", *args],
                cwd=str(ROOT),
                stdout=stdout_handle,
                stderr=stderr_handle,
                env=env,
                check=False,
            )
        stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
        stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
        return proc.returncode, stdout, stderr


class CliTests(unittest.TestCase):
    def test_help_and_version(self):
        code, stdout, stderr = run_cli(["--help"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("reconstruct", stdout)
        self.assertIn("membership", stdout)
        self.assertIn("validate", stdout)
        code, stdout, stderr = run_cli(["--version"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("1.0.0", stdout)

    def test_reconstruct_table_and_json(self):
        code, stdout, stderr = run_cli(["reconstruct"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("历史预期校验: PASS", stdout)
        for expected in ("4977", "3500", "3474", "3749", "3103", "3141", "3115", "2880", "733", "1364"):
            self.assertIn(expected, stdout)

        with temp_directory() as base:
            out = base / "reconstruction.json"
            code, stdout, stderr = run_cli(["reconstruct", "--format", "json", "--out", str(out)])
            self.assertEqual(code, 0, stderr)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["total"], 4977)
            self.assertEqual(payload["subset_counts"]["RVC"], 2880)
            self.assertEqual(payload["verdict_counts"], {"good": 2880, "middle": 1364, "bad": 733})
            self.assertTrue(payload["expected_validation"]["checked"])
            self.assertTrue(payload["expected_validation"]["passed"])
            self.assertEqual(len(payload["mask_counts"]), 24)

    def test_reconstruct_csv(self):
        code, stdout, stderr = run_cli(["reconstruct", "--format", "csv"])
        self.assertEqual(code, 0, stderr)
        lines = stdout.splitlines()
        self.assertEqual(lines[0], "subset,normal,benign,malignant,total")
        self.assertEqual(lines[1], "Full,1578,2136,1263,4977")
        self.assertEqual(lines[8], "RVC,1303,1114,463,2880")

    def test_reconstruct_custom_table_without_and_with_verify_defaults(self):
        with temp_directory() as base:
            table = base / "custom_masks.csv"
            lines = ["class,r_pass,v_pass,c_pass,count"]
            for class_name in CLASSES:
                for mask in MASK_ORDER:
                    lines.append(f"{class_name},{mask[0]},{mask[1]},{mask[2]},1")
            table.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            out = base / "custom.json"
            code, stdout, stderr = run_cli(
                ["reconstruct", "--table", str(table), "--format", "json", "--out", str(out)]
            )
            self.assertEqual(code, 0, stderr)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["total"], 24)
            self.assertFalse(payload["expected_validation"]["checked"])
            self.assertIsNone(payload["expected_validation"]["passed"])
            code, stdout, stderr = run_cli(
                [
                    "reconstruct",
                    "--table",
                    str(table),
                    "--verify-defaults",
                    "--format",
                    "json",
                ]
            )
            self.assertEqual(code, 1)
            self.assertIn("错误", stderr)

    def test_validate_cli(self):
        code, stdout, stderr = run_cli(["validate"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("结果: PASS", stdout)
        self.assertIn("[PASS]", stdout)
        code, stdout, stderr = run_cli(["validate", "--json"])
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["problems"], [])

    def test_membership_cli_example(self):
        with temp_directory() as base:
            out = base / "members.csv"
            agg = base / "aggregate.json"
            code, stdout, stderr = run_cli(
                [
                    "membership",
                    "--scores",
                    str(ROOT / "examples" / "synthetic_scores.csv"),
                    "--out",
                    str(out),
                    "--aggregate-out",
                    str(agg),
                ]
            )
            self.assertEqual(code, 0, stderr)
            summary = json.loads(stdout)
            self.assertEqual(summary["input_rows"], 13)
            self.assertEqual(summary["subset_counts"]["RVC"], 2)
            self.assertEqual(summary["verdict_counts"], {"good": 2, "middle": 9, "bad": 2})
            self.assertNotIn("SYN_", stdout)
            self.assertTrue(out.is_file())
            self.assertTrue(agg.is_file())
            self.assertNotIn("sample_id", agg.read_text(encoding="utf-8"))
            with out.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 13)
            self.assertEqual(rows[0]["sample_id"], "SYN_N001")
            self.assertEqual(rows[0]["verdict"], "good")

    def test_membership_nonfinite_cli_fails_cleanly(self):
        with temp_directory() as base:
            out = base / "members.csv"
            code, stdout, stderr = run_cli(
                [
                    "membership",
                    "--scores",
                    str(ROOT / "examples" / "synthetic_scores_nonfinite.csv"),
                    "--out",
                    str(out),
                ]
            )
            self.assertEqual(code, 1)
            self.assertIn("错误", stderr)
            self.assertFalse(out.exists())

    def test_membership_invalid_threshold_cli_fails(self):
        with temp_directory() as base:
            out = base / "members.csv"
            code, stdout, stderr = run_cli(
                [
                    "membership",
                    "--scores",
                    str(ROOT / "examples" / "synthetic_scores.csv"),
                    "--out",
                    str(out),
                    "--r-pcr-min",
                    "1.5",
                ]
            )
            self.assertEqual(code, 1)
            self.assertIn("错误", stderr)
            self.assertFalse(out.exists())

    def test_membership_custom_threshold_edges_cli(self):
        with temp_directory() as base:
            scores = base / "scores.csv"
            scores.write_text(
                "sample_id,class,r_pcr,r_q,v_pcr,v_q,c_pcr\n"
                "SYN_EDGE1,normal,0.70,0.80,0.60,0.70,0.40\n"
                "SYN_EDGE2,normal,0.699999,0.80,0.60,0.70,0.40\n",
                encoding="utf-8",
                newline="\n",
            )
            out = base / "out.csv"
            code, stdout, stderr = run_cli(
                [
                    "membership",
                    "--scores",
                    str(scores),
                    "--out",
                    str(out),
                    "--r-pcr-min",
                    "0.70",
                    "--r-q-min",
                    "0.80",
                    "--v-pcr-min",
                    "0.60",
                    "--v-q-min",
                    "0.70",
                    "--c-pcr-min",
                    "0.40",
                ]
            )
            self.assertEqual(code, 0, stderr)
            summary = json.loads(stdout)
            self.assertEqual(summary["thresholds"]["r_pcr_min"], 0.70)
            self.assertEqual(summary["verdict_counts"], {"good": 1, "middle": 1, "bad": 0})
            with out.open("r", encoding="utf-8", newline="") as handle:
                rows = {row["sample_id"]: row for row in csv.DictReader(handle)}
            self.assertEqual(rows["SYN_EDGE1"]["verdict"], "good")
            self.assertEqual(rows["SYN_EDGE2"]["pass_count"], "2")
            self.assertEqual(rows["SYN_EDGE2"]["VC"], "1")

    def test_bad_command_returns_nonzero(self):
        code, stdout, stderr = run_cli(["unknown-command"])
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
