from __future__ import annotations

import csv
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
EXAMPLES_DIR = ROOT / "examples"

FORBIDDEN_EXTENSIONS = {
    ".pth",
    ".pt",
    ".ckpt",
    ".bin",
    ".safetensors",
    ".onnx",
    ".npy",
    ".npz",
    ".pkl",
    ".pickle",
    ".doc",
    ".docx",
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tif",
    ".tiff",
    ".dcm",
    ".zip",
    ".tar",
    ".gz",
}

HISTORICAL_SAMPLE_ID_RE = re.compile(r"\bS_[0-9a-fA-F]{6,}\b")
FORBIDDEN_DATA_HEADERS = {
    "sample_id",
    "patient_id",
    "image_path",
    "image_id",
    "study_id",
    "leakage_group_id",
    "probability",
    "probabilities",
    "lpm_p_y",
}


class PrivacyBoundaryTests(unittest.TestCase):
    def test_no_forbidden_binary_or_media_files(self):
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            if any(part in {".git", "__pycache__", ".venv", ".pytest_cache", "private", "outputs"} for part in path.relative_to(ROOT).parts):
                continue
            self.assertNotIn(
                path.suffix.lower(),
                FORBIDDEN_EXTENSIONS,
                f"发现禁止分发文件类型: {path.relative_to(ROOT)}",
            )

    def test_no_historical_sample_ids_in_text_files(self):
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            if any(part in {".git", "__pycache__", ".venv", ".pytest_cache", "private", "outputs"} for part in path.relative_to(ROOT).parts) or path.suffix.lower() == ".pyc":
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            match = HISTORICAL_SAMPLE_ID_RE.search(text)
            self.assertIsNone(
                match,
                f"{path.relative_to(ROOT)} 发现疑似历史 sample_id 模式: {match.group(0) if match else ''}",
            )

    def test_data_csvs_are_aggregate_only(self):
        csv_files = sorted(DATA_DIR.glob("*.csv"))
        self.assertEqual(
            {path.name for path in csv_files},
            {
                "joint_pass_masks.csv",
                "subset_class_counts.csv",
                "verdict_by_class.csv",
                "controlled_summary_by_condition.csv",
            },
        )
        for path in csv_files:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                header = set(reader.fieldnames or [])
                self.assertFalse(
                    header & FORBIDDEN_DATA_HEADERS,
                    f"{path.name} 含禁止的逐样本列: {sorted(header & FORBIDDEN_DATA_HEADERS)}",
                )
                for row in reader:
                    for value in row.values():
                        self.assertNotRegex(value, HISTORICAL_SAMPLE_ID_RE)

    def test_examples_use_only_synthetic_ids(self):
        for path in sorted(EXAMPLES_DIR.glob("*.csv")):
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertIn("sample_id", reader.fieldnames or [])
                for row in reader:
                    self.assertTrue(
                        row["sample_id"].startswith("SYN_"),
                        f"{path.name} 的示例 ID 必须以 SYN_ 开头",
                    )
                    self.assertIsNone(HISTORICAL_SAMPLE_ID_RE.search(row["sample_id"]))

    def test_data_provenance_privacy_flags(self):
        provenance = json.loads((DATA_DIR / "provenance.json").read_text(encoding="utf-8"))
        self.assertFalse(provenance["server_side_aggregation"]["row_level_data_exported"])
        self.assertTrue(all(value is False for value in provenance["privacy"].values()))
        self.assertEqual(
            provenance["expected"]["verdict_counts"],
            {"good": 2880, "middle": 1364, "bad": 733},
        )


if __name__ == "__main__":
    unittest.main()
