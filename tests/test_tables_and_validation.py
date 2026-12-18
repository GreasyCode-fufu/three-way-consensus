from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from tests._temp import temp_directory
from three_way_consensus.core import (
    CLASSES,
    EXPECTED_CLASS_COUNTS,
    EXPECTED_SUBSET_COUNTS,
    EXPECTED_VERDICT_COUNTS,
    SUBSETS,
    DataFormatError,
    compare_expected_counts,
)
from three_way_consensus.tables import (
    DEFAULT_CONTROLLED_SUMMARY,
    DEFAULT_DATA_DIR,
    DEFAULT_MASK_TABLE,
    DEFAULT_PROVENANCE,
    CONTROLLED_SUMMARY_FIELDS,
    load_controlled_summary,
    load_subset_class_counts,
    load_verdict_by_class,
    read_strict_csv,
    reconstruct_from_table_file,
    sha256_file,
    verify_sha256sums,
)
from three_way_consensus.validation import validate_release_data


ROOT = Path(__file__).resolve().parents[1]


class BundledDataTests(unittest.TestCase):
    def test_bundled_masks_reconstruct_expected_counts(self):
        rec = reconstruct_from_table_file(DEFAULT_MASK_TABLE)
        self.assertEqual(rec.total, 4977)
        self.assertEqual(rec.subset_counts, EXPECTED_SUBSET_COUNTS)
        self.assertEqual(rec.verdict_counts, EXPECTED_VERDICT_COUNTS)
        self.assertEqual(rec.subset_class_counts, EXPECTED_CLASS_COUNTS)
        self.assertEqual(compare_expected_counts(rec), [])
        self.assertEqual(len(rec.mask_rows()), 24)
        self.assertEqual(rec.verdict_counts, {"good": 2880, "middle": 1364, "bad": 733})

        # Exact joint-mask capture values (class order normal/benign/malignant).
        self.assertEqual(rec.mask_counts["normal"][(0, 0, 0)], 59)
        self.assertEqual(rec.mask_counts["normal"][(1, 1, 1)], 1303)
        self.assertEqual(rec.mask_counts["benign"][(0, 0, 0)], 372)
        self.assertEqual(rec.mask_counts["benign"][(1, 1, 1)], 1114)
        self.assertEqual(rec.mask_counts["malignant"][(0, 0, 1)], 187)
        self.assertEqual(rec.mask_counts["malignant"][(1, 1, 1)], 463)
        self.assertEqual(sum(rec.mask_counts["normal"].values()), 1578)
        self.assertEqual(sum(rec.mask_counts["benign"].values()), 2136)
        self.assertEqual(sum(rec.mask_counts["malignant"].values()), 1263)

    def test_bundled_derived_tables_match_reconstruction(self):
        rec = reconstruct_from_table_file(DEFAULT_MASK_TABLE)
        subset_table = load_subset_class_counts(DEFAULT_DATA_DIR / "subset_class_counts.csv")
        self.assertEqual(set(subset_table), set(SUBSETS))
        for subset in SUBSETS:
            self.assertEqual(
                subset_table[subset],
                {**rec.subset_class_counts[subset], "total": rec.subset_counts[subset]},
            )
        verdict_table = load_verdict_by_class(DEFAULT_DATA_DIR / "verdict_by_class.csv")
        for class_name in CLASSES:
            self.assertEqual(
                verdict_table[class_name],
                {**rec.verdict_by_class[class_name], "total": rec.class_totals[class_name]},
            )
        self.assertEqual(
            verdict_table["total"],
            {**rec.verdict_counts, "total": rec.total},
        )

    def test_controlled_summary_safe_and_expected_values(self):
        rows = load_controlled_summary(DEFAULT_CONTROLLED_SUMMARY)
        self.assertEqual(len(rows), 20)
        self.assertEqual(set(rows[0]), set(CONTROLLED_SUMMARY_FIELDS))
        forbidden = {
            "sample_id",
            "patient_id",
            "image_path",
            "patient",
            "probability",
            "probabilities",
        }
        self.assertFalse(forbidden & set(rows[0]))
        self.assertEqual(
            sha256_file(DEFAULT_CONTROLLED_SUMMARY),
            "6a44492f6668515873d32f7f5dbb50f867f446157533888266acfcf8c03e32bc",
        )
        by_key = {
            (
                row["aggregation_level"],
                row["origin"],
                row["experiment"],
                row["model"],
                row["subset_type"],
            ): row
            for row in rows
        }
        self.assertAlmostEqual(
            float(by_key[("condition", "controlled_new", "A", "resnet34", "Full")]["macro_f1_mean"]),
            0.8656789969316344,
            places=12,
        )
        self.assertAlmostEqual(
            float(by_key[("condition", "controlled_new", "A", "resnet34", "RVC")]["macro_f1_mean"]),
            0.9009593545169525,
            places=12,
        )
        self.assertAlmostEqual(
            float(
                by_key[
                    ("condition", "legacy_locked", "legacy", "resnet34", "Full")
                ]["macro_f1_mean"]
            ),
            0.8763601745223698,
            places=12,
        )

    def test_sha256sums_and_full_release_validation_pass(self):
        self.assertEqual(verify_sha256sums(DEFAULT_DATA_DIR), [])
        result = validate_release_data()
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["problems"], [])
        self.assertTrue(result["checks"])
        self.assertEqual(result["reconstruction"]["subset_counts"], EXPECTED_SUBSET_COUNTS)
        provenance = json.loads(DEFAULT_PROVENANCE.read_text(encoding="utf-8"))
        self.assertEqual(provenance["expected"]["subset_counts"], EXPECTED_SUBSET_COUNTS)
        self.assertEqual(provenance["expected"]["verdict_counts"], EXPECTED_VERDICT_COUNTS)
        self.assertFalse(provenance["server_side_aggregation"]["row_level_data_exported"])
        self.assertTrue(all(value is False for value in provenance["privacy"].values()))

    def test_validation_detects_tampered_data(self):
        with temp_directory() as base:
            target = base / "data"
            shutil.copytree(DEFAULT_DATA_DIR, target)
            mask_file = target / "joint_pass_masks.csv"
            content = mask_file.read_text(encoding="utf-8")
            changed = content.replace("normal,0,0,0,59", "normal,0,0,0,60", 1)
            self.assertNotEqual(content, changed)
            mask_file.write_text(changed, encoding="utf-8", newline="\n")
            result = validate_release_data(target)
            self.assertFalse(result["ok"])
            self.assertTrue(result["problems"])
            self.assertTrue(
                any("SHA256SUMS" in item or "normal" in item for item in result["problems"]),
                result["problems"],
            )

    def test_validation_detects_missing_row_in_controlled_summary(self):
        with temp_directory() as base:
            target = base / "data"
            shutil.copytree(DEFAULT_DATA_DIR, target)
            controlled = target / "controlled_summary_by_condition.csv"
            lines = controlled.read_text(encoding="utf-8").splitlines()
            controlled.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8", newline="\n")
            result = validate_release_data(target)
            self.assertFalse(result["ok"])
            self.assertTrue(any("SHA256SUMS" in item or "20" in item for item in result["problems"]))


class CsvParserTests(unittest.TestCase):
    def test_read_strict_csv_rejects_bad_headers_and_rows(self):
        with temp_directory() as base:
            missing_col = base / "missing.csv"
            missing_col.write_text("a,b\n1,2\n", encoding="utf-8", newline="\n")
            with self.assertRaises(DataFormatError):
                read_strict_csv(missing_col, ("a", "b", "c"))
            extra_col = base / "extra.csv"
            extra_col.write_text("a,b,c\n1,2,3\n", encoding="utf-8", newline="\n")
            with self.assertRaises(DataFormatError):
                read_strict_csv(extra_col, ("a", "b"), exact_header=True)
            dup_header = base / "dup.csv"
            dup_header.write_text("a,a\n1,2\n", encoding="utf-8", newline="\n")
            with self.assertRaises(DataFormatError):
                read_strict_csv(dup_header, ("a",))
            truncated = base / "truncated.csv"
            truncated.write_text("a,b\n1\n", encoding="utf-8", newline="\n")
            with self.assertRaises(DataFormatError):
                read_strict_csv(truncated, ("a", "b"))
            too_many = base / "too_many.csv"
            too_many.write_text("a,b\n1,2,3\n", encoding="utf-8", newline="\n")
            with self.assertRaises(DataFormatError):
                read_strict_csv(too_many, ("a", "b"))
            empty = base / "empty.csv"
            empty.write_text("", encoding="utf-8", newline="\n")
            with self.assertRaises(DataFormatError):
                read_strict_csv(empty, ("a",))

    def test_subset_and_verdict_parsers_reject_bad_rows(self):
        with temp_directory() as base:
            bad_totals = base / "subset_bad.csv"
            bad_totals.write_text(
                "subset,normal,benign,malignant,total\nFull,1,2,3,7\n",
                encoding="utf-8",
                newline="\n",
            )
            with self.assertRaises(DataFormatError):
                load_subset_class_counts(bad_totals)
            bad_verdict = base / "verdict_bad.csv"
            bad_verdict.write_text(
                "class,good,middle,bad,total\nnormal,1,1,1,4\n",
                encoding="utf-8",
                newline="\n",
            )
            with self.assertRaises(DataFormatError):
                load_verdict_by_class(bad_verdict)


if __name__ == "__main__":
    unittest.main()
