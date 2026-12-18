from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path

from tests._temp import temp_directory
from three_way_consensus.core import (
    DataFormatError,
    ScoreError,
    Thresholds,
)
from three_way_consensus.membership import (
    MEMBERSHIP_OUTPUT_FIELDS,
    REQUIRED_SCORE_FIELDS,
    run_membership,
)


ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_SCORES = ROOT / "examples" / "synthetic_scores.csv"

HEADER = list(REQUIRED_SCORE_FIELDS)


def write_scores(path: Path, rows: list[dict[str, str]], header: list[str] | None = None) -> None:
    fieldnames = header if header is not None else HEADER
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class MembershipTests(unittest.TestCase):
    def test_example_scores_membership_and_aggregate_summary(self):
        with temp_directory() as base:
            out = base / "members.csv"
            agg = base / "aggregate.json"
            summary = run_membership(SYNTHETIC_SCORES, out, aggregate_out=agg)
            self.assertEqual(summary["input_rows"], 13)
            self.assertEqual(summary["total"], 13)
            self.assertEqual(
                summary["subset_counts"],
                {
                    "Full": 13,
                    "R": 7,
                    "V": 7,
                    "C": 7,
                    "RV": 4,
                    "RC": 4,
                    "VC": 4,
                    "RVC": 2,
                },
            )
            self.assertEqual(summary["verdict_counts"], {"good": 2, "middle": 9, "bad": 2})
            self.assertEqual(
                summary["class_totals"],
                {"normal": 4, "benign": 4, "malignant": 5},
            )
            self.assertEqual(
                summary["subset_class_counts"]["R"],
                {"normal": 2, "benign": 3, "malignant": 2},
            )
            self.assertEqual(len(summary["mask_counts"]), 24)
            self.assertTrue(out.is_file())
            self.assertTrue(agg.is_file())

            with out.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, list(MEMBERSHIP_OUTPUT_FIELDS))
                rows = list(reader)
            self.assertEqual(len(rows), 13)
            by_id = {row["sample_id"]: row for row in rows}
            self.assertEqual(by_id["SYN_N001"]["verdict"], "good")
            self.assertEqual(by_id["SYN_N001"]["pass_count"], "3")
            for subset in ("R", "V", "C", "RV", "RC", "VC", "RVC"):
                self.assertEqual(by_id["SYN_N001"][subset], "1")

            self.assertEqual(by_id["SYN_N002"]["r_pass"], "0")
            self.assertEqual(by_id["SYN_N002"]["v_pass"], "1")
            self.assertEqual(by_id["SYN_N002"]["c_pass"], "1")
            self.assertEqual(by_id["SYN_N002"]["verdict"], "middle")
            self.assertEqual(by_id["SYN_N002"]["VC"], "1")
            self.assertEqual(by_id["SYN_N002"]["RVC"], "0")
            self.assertEqual(by_id["SYN_N002"]["RC"], "0")

            self.assertEqual(by_id["SYN_N004"]["c_pass"], "0")
            self.assertEqual(by_id["SYN_N004"]["verdict"], "middle")
            self.assertEqual(by_id["SYN_N004"]["RV"], "1")
            self.assertEqual(by_id["SYN_N004"]["C"], "0")

            self.assertEqual(by_id["SYN_B001"]["R"], "1")
            self.assertEqual(by_id["SYN_B001"]["V"], "0")
            self.assertEqual(by_id["SYN_B001"]["C"], "1")
            self.assertEqual(by_id["SYN_B001"]["RC"], "1")
            self.assertEqual(by_id["SYN_B001"]["RVC"], "0")
            self.assertEqual(by_id["SYN_B002"]["R"], "1")
            self.assertEqual(by_id["SYN_B002"]["V"], "0")
            self.assertEqual(by_id["SYN_B002"]["C"], "0")
            self.assertEqual(by_id["SYN_B003"]["V"], "1")
            self.assertEqual(by_id["SYN_B003"]["R"], "0")
            self.assertEqual(by_id["SYN_B003"]["C"], "0")
            self.assertEqual(by_id["SYN_M001"]["C"], "1")
            self.assertEqual(by_id["SYN_M001"]["R"], "0")
            self.assertEqual(by_id["SYN_M001"]["V"], "0")
            self.assertEqual(by_id["SYN_M005"]["verdict"], "bad")
            self.assertEqual(by_id["SYN_M005"]["pass_count"], "0")
            self.assertEqual(by_id["SYN_M005"]["RVC"], "0")

            aggregate = json.loads(agg.read_text(encoding="utf-8"))
            self.assertEqual(aggregate, summary)
            self.assertNotIn("sample_id", agg.read_text(encoding="utf-8"))
            self.assertNotIn("SYN_", agg.read_text(encoding="utf-8"))

    def test_nonfinite_and_invalid_values_rejected_without_output(self):
        bad_values = ["NaN", "nan", "inf", "-inf", "Infinity", "", "abc", "-0.01", "1.01"]
        with temp_directory() as base:
            for index, bad in enumerate(bad_values):
                with self.subTest(value=bad):
                    scores = base / f"scores_{index}.csv"
                    out = base / f"out_{index}.csv"
                    agg = base / f"agg_{index}.json"
                    row = {
                        "sample_id": "SYN_BAD",
                        "class": "normal",
                        "r_pcr": "0.9",
                        "r_q": "0.9",
                        "v_pcr": "0.9",
                        "v_q": "0.9",
                        "c_pcr": "0.9",
                    }
                    row["r_q"] = bad
                    write_scores(scores, [row])
                    with self.assertRaises(ScoreError):
                        run_membership(scores, out, aggregate_out=agg)
                    self.assertFalse(out.exists())
                    self.assertFalse(agg.exists())

    def test_error_does_not_overwrite_existing_output(self):
        with temp_directory() as base:
            scores = base / "scores.csv"
            out = base / "existing.csv"
            out.write_text("KEEP_ME\n", encoding="utf-8", newline="\n")
            write_scores(
                scores,
                [
                    {
                        "sample_id": "SYN_BAD",
                        "class": "normal",
                        "r_pcr": "nan",
                        "r_q": "0.9",
                        "v_pcr": "0.9",
                        "v_q": "0.9",
                        "c_pcr": "0.9",
                    }
                ],
            )
            with self.assertRaises(ScoreError):
                run_membership(scores, out)
            self.assertEqual(out.read_text(encoding="utf-8"), "KEEP_ME\n")

    def test_nonfinite_example_file_rejected(self):
        with temp_directory() as base:
            out = base / "out.csv"
            with self.assertRaises(ScoreError):
                run_membership(ROOT / "examples" / "synthetic_scores_nonfinite.csv", out)
            self.assertFalse(out.exists())

    def test_structural_errors(self):
        with temp_directory() as base:
            valid_row = {
                "sample_id": "SYN_1",
                "class": "normal",
                "r_pcr": "0.9",
                "r_q": "0.9",
                "v_pcr": "0.9",
                "v_q": "0.9",
                "c_pcr": "0.9",
            }

            # Missing required column
            path = base / "missing_col.csv"
            write_scores(
                path,
                [
                    {
                        key: value
                        for key, value in valid_row.items()
                        if key != "c_pcr"
                    }
                ],
                header=[name for name in HEADER if name != "c_pcr"],
            )
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out1.csv")

            # Duplicate sample_id
            path = base / "duplicate.csv"
            write_scores(path, [valid_row, dict(valid_row)])
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out2.csv")

            # Empty sample_id
            path = base / "empty_id.csv"
            write_scores(path, [{**valid_row, "sample_id": "  "}])
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out3.csv")

            # Invalid class
            path = base / "bad_class.csv"
            write_scores(path, [{**valid_row, "class": "unknown"}])
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out4.csv")

            # Empty data section
            path = base / "empty.csv"
            write_scores(path, [])
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out5.csv")

            # Output path equals input path
            path = base / "same.csv"
            write_scores(path, [valid_row])
            with self.assertRaises(DataFormatError):
                run_membership(path, path)

            # Row with too many columns
            path = base / "too_many.csv"
            path.write_text(
                ",".join(HEADER) + "\nSYN_1,normal,0.9,0.9,0.9,0.9,0.9,EXTRA\n",
                encoding="utf-8",
                newline="\n",
            )
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out6.csv")

            # Duplicate header name
            path = base / "dup_header.csv"
            path.write_text(
                "sample_id,class,r_pcr,r_pcr,v_pcr,v_q,c_pcr\n"
                "SYN_1,normal,0.9,0.9,0.9,0.9,0.9\n",
                encoding="utf-8",
                newline="\n",
            )
            with self.assertRaises(DataFormatError):
                run_membership(path, base / "out7.csv")

    def test_historical_class_aliases_and_extra_columns(self):
        with temp_directory() as base:
            scores = base / "aliases.csv"
            out = base / "out.csv"
            path = ROOT / "examples" / "synthetic_scores.csv"
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                rows = list(reader)
            for row in rows:
                if row["sample_id"] == "SYN_N001":
                    row["class"] = "body_of_stomach_normal"
                elif row["sample_id"] == "SYN_B001":
                    row["class"] = "Benign_lesions"
                elif row["sample_id"] == "SYN_M001":
                    row["class"] = "Malignant_lesions"
                row["note"] = "private-extra-column"
            with scores.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=HEADER + ["note"],
                    lineterminator="\n",
                )
                writer.writeheader()
                writer.writerows(rows)
            summary = run_membership(scores, out)
            self.assertEqual(summary["total"], 13)
            with out.open("r", encoding="utf-8", newline="") as handle:
                out_rows = list(csv.DictReader(handle))
            by_id = {row["sample_id"]: row for row in out_rows}
            self.assertEqual(by_id["SYN_N001"]["class"], "normal")
            self.assertEqual(by_id["SYN_B001"]["class"], "benign")
            self.assertEqual(by_id["SYN_M001"]["class"], "malignant")
            self.assertEqual(summary["class_totals"], {"normal": 4, "benign": 4, "malignant": 5})

    def test_custom_thresholds(self):
        with temp_directory() as base:
            scores = base / "scores.csv"
            out = base / "out.csv"
            write_scores(
                scores,
                [
                    {
                        "sample_id": "SYN_T1",
                        "class": "normal",
                        "r_pcr": "0.75",
                        "r_q": "0.80",
                        "v_pcr": "0.70",
                        "v_q": "0.65",
                        "c_pcr": "0.55",
                    },
                    {
                        "sample_id": "SYN_T2",
                        "class": "normal",
                        "r_pcr": "0.749999",
                        "r_q": "0.80",
                        "v_pcr": "0.70",
                        "v_q": "0.649999",
                        "c_pcr": "0.55",
                    },
                ],
            )
            thresholds = Thresholds(0.75, 0.80, 0.70, 0.65, 0.55)
            summary = run_membership(scores, out, thresholds=thresholds)
            self.assertEqual(summary["thresholds"], thresholds.to_dict())
            self.assertEqual(summary["verdict_counts"], {"good": 1, "middle": 1, "bad": 0})
            with out.open("r", encoding="utf-8", newline="") as handle:
                rows = {row["sample_id"]: row for row in csv.DictReader(handle)}
            self.assertEqual(rows["SYN_T1"]["verdict"], "good")
            self.assertEqual(rows["SYN_T2"]["pass_count"], "1")
            self.assertEqual(rows["SYN_T2"]["C"], "1")


if __name__ == "__main__":
    unittest.main()
