from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests._temp import temp_directory


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "capture_aggregates_server_side.py"


def run_capture(args: list[str]) -> tuple[int, str, str]:
    with temp_directory() as log_dir:
        stdout_path = log_dir / "stdout.txt"
        stderr_path = log_dir / "stderr.txt"
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        with stdout_path.open("wb") as stdout_handle, stderr_path.open("wb") as stderr_handle:
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), *args],
                cwd=str(ROOT),
                stdout=stdout_handle,
                stderr=stderr_handle,
                env=env,
                check=False,
            )
        return (
            proc.returncode,
            stdout_path.read_text(encoding="utf-8", errors="replace"),
            stderr_path.read_text(encoding="utf-8", errors="replace"),
        )


class CaptureScriptTests(unittest.TestCase):
    def _write_fixtures(self, base: Path) -> tuple[Path, Path, Path]:
        r_rows = [
            # id, path, true_label, r_pcr, r_q, r_grade, v_pcr, v_q, v_grade, c_rate
            ("CAP_N1", "body_of_stomach_normal", 2, "0.90", "0.90", "A", "0.80", "0.80", "B", "0.90"),
            ("CAP_N2", "body_of_stomach_normal", 2, "0.60", "0.60", "C", "0.60", "0.599999", "D", "0.50"),
            ("CAP_B1", "Benign_lesions", 0, "0.599999", "0.90", "D", "0.90", "0.90", "A", "0.499999"),
            ("CAP_M1", "Malignant_lesions", 1, "0.10", "0.20", "E", "0.20", "0.30", "E", "0.20"),
        ]
        r_path = base / "r.csv"
        v_path = base / "v.csv"
        c_path = base / "c.csv"
        r_lines = ["sample_id,image_path,pred_correct_rate,mean_confidence,grade,true_label"]
        v_lines = ["sample_id,image_path,pred_correct_rate,mean_confidence,grade,true_label"]
        c_lines = ["sample_id,image_path,cufit_lpm_correct_rate,subclass"]
        subclass = {
            "body_of_stomach_normal": "normal",
            "Benign_lesions": "benign",
            "Malignant_lesions": "malignant",
        }
        for sid, folder, label, r_pcr, r_q, r_grade, v_pcr, v_q, v_grade, c_rate in r_rows:
            image_path = f"/synthetic/{folder}/{sid}.jpg"
            r_lines.append(f"{sid},{image_path},{r_pcr},{r_q},{r_grade},{label}")
            v_lines.append(f"{sid},{image_path},{v_pcr},{v_q},{v_grade},{label}")
            c_lines.append(f"{sid},{image_path},{c_rate},{subclass[folder]}")
        r_path.write_text("\n".join(r_lines) + "\n", encoding="utf-8", newline="\n")
        v_path.write_text("\n".join(v_lines) + "\n", encoding="utf-8", newline="\n")
        c_path.write_text("\n".join(c_lines) + "\n", encoding="utf-8", newline="\n")
        return r_path, v_path, c_path

    def test_capture_stdout_aggregates_only(self):
        with temp_directory() as base:
            r_path, v_path, c_path = self._write_fixtures(base)
            code, stdout, stderr = run_capture(
                [
                    "--resnet-csv",
                    str(r_path),
                    "--vit-csv",
                    str(v_path),
                    "--cufit-csv",
                    str(c_path),
                    "--stdout",
                ]
            )
            self.assertEqual(code, 0, stderr)
            self.assertNotIn("CAP_", stdout)
            self.assertNotIn("/synthetic/", stdout)
            bundle = json.loads(stdout)
            self.assertEqual(len(bundle["joint_pass_masks"]), 24)
            self.assertEqual(
                bundle["metadata"]["subset_counts"],
                {
                    "Full": 4,
                    "R": 2,
                    "V": 2,
                    "C": 2,
                    "RV": 1,
                    "RC": 2,
                    "VC": 1,
                    "RVC": 1,
                },
            )
            self.assertEqual(
                bundle["metadata"]["verdict_counts"],
                {"good": 1, "middle": 2, "bad": 1},
            )
            self.assertEqual(
                bundle["metadata"]["row_counts"], {"R": 4, "V": 4, "C": 4}
            )
            self.assertFalse(bundle["metadata"]["row_level_data_exported"])
            self.assertEqual(bundle["metadata"]["grade_abc_vs_pcr_q_mismatch"], {"R": 0, "V": 0})
            mask_map = {
                (row["class"], row["r_pass"], row["v_pass"], row["c_pass"]): row["count"]
                for row in bundle["joint_pass_masks"]
            }
            self.assertEqual(mask_map[("normal", 1, 1, 1)], 1)
            self.assertEqual(mask_map[("normal", 1, 0, 1)], 1)
            self.assertEqual(mask_map[("benign", 0, 1, 0)], 1)
            self.assertEqual(mask_map[("malignant", 0, 0, 0)], 1)
            subset_rows = {row["subset"]: row for row in bundle["subset_class_counts"]}
            self.assertEqual(
                subset_rows["R"],
                {"subset": "R", "normal": 2, "benign": 0, "malignant": 0, "total": 2},
            )
            verdict_rows = {row["class"]: row for row in bundle["verdict_by_class"]}
            self.assertEqual(verdict_rows["normal"]["good"], 1)
            self.assertEqual(verdict_rows["total"], {
                "class": "total",
                "good": 1,
                "middle": 2,
                "bad": 1,
                "total": 4,
            })
            for source in ("R", "V", "C"):
                self.assertEqual(len(bundle["metadata"]["input_sha256"][source]), 64)

    def test_capture_out_dir_and_no_row_level_fields(self):
        with temp_directory() as base:
            r_path, v_path, c_path = self._write_fixtures(base)
            out_dir = base / "out"
            code, stdout, stderr = run_capture(
                [
                    "--resnet-csv",
                    str(r_path),
                    "--vit-csv",
                    str(v_path),
                    "--cufit-csv",
                    str(c_path),
                    "--out-dir",
                    str(out_dir),
                ]
            )
            self.assertEqual(code, 0, stderr)
            self.assertEqual(stdout, "")
            self.assertEqual(
                {path.name for path in out_dir.iterdir()},
                {
                    "joint_pass_masks.csv",
                    "subset_class_counts.csv",
                    "verdict_by_class.csv",
                    "capture_metadata.json",
                },
            )
            for path in out_dir.iterdir():
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("CAP_", text)
                self.assertNotIn("/synthetic/", text)
                if path.suffix == ".csv":
                    header = text.splitlines()[0].split(",")
                    self.assertNotIn("sample_id", header)
                    self.assertNotIn("image_path", header)
            self.assertTrue(
                (out_dir / "joint_pass_masks.csv")
                .read_text(encoding="utf-8")
                .startswith("class,r_pass,v_pass,c_pass,count\n")
            )

    def test_capture_expect_historical_rejects_synthetic(self):
        with temp_directory() as base:
            r_path, v_path, c_path = self._write_fixtures(base)
            code, stdout, stderr = run_capture(
                [
                    "--resnet-csv",
                    str(r_path),
                    "--vit-csv",
                    str(v_path),
                    "--cufit-csv",
                    str(c_path),
                    "--stdout",
                    "--expect-historical",
                ]
            )
            self.assertEqual(code, 1)
            self.assertIn("哈希", stderr)
            self.assertEqual(stdout, "")


if __name__ == "__main__":
    unittest.main()
