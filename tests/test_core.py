from __future__ import annotations

import unittest

from three_way_consensus.core import (
    CLASSES,
    MASK_ORDER,
    DataFormatError,
    ScoreError,
    Thresholds,
    compare_expected_counts,
    evaluate_scores,
    reconstruct_from_mask_counts,
    reconstruct_from_mask_rows,
)


def make_mask_counts(counts: dict[str, dict[tuple[int, int, int], int]]):
    return {
        class_name: {mask: counts.get(class_name, {}).get(mask, 0) for mask in MASK_ORDER}
        for class_name in CLASSES
    }


class ThresholdAndDecisionTests(unittest.TestCase):
    def test_exact_boundaries_pass(self):
        decision = evaluate_scores(0.60, 0.60, 0.60, 0.60, 0.50)
        self.assertEqual(decision.mask, (1, 1, 1))
        self.assertEqual(decision.pass_count, 3)
        self.assertEqual(decision.verdict, "good")
        self.assertEqual(
            decision.memberships(),
            {
                "Full": True,
                "R": True,
                "V": True,
                "C": True,
                "RV": True,
                "RC": True,
                "VC": True,
                "RVC": True,
            },
        )

    def test_each_threshold_just_below_fails(self):
        cases = [
            ("r_pcr", (0.599999, 0.90, 0.90, 0.90, 0.90), (0, 1, 1)),
            ("r_q", (0.90, 0.599999, 0.90, 0.90, 0.90), (0, 1, 1)),
            ("v_pcr", (0.90, 0.90, 0.599999, 0.90, 0.90), (1, 0, 1)),
            ("v_q", (0.90, 0.90, 0.90, 0.599999, 0.90), (1, 0, 1)),
            ("c_pcr", (0.90, 0.90, 0.90, 0.90, 0.499999), (1, 1, 0)),
        ]
        for name, args, expected_mask in cases:
            with self.subTest(field=name):
                decision = evaluate_scores(*args)
                self.assertEqual(decision.mask, expected_mask)
                self.assertEqual(decision.pass_count, sum(expected_mask))
                self.assertEqual(decision.verdict, "middle")

    def test_all_eight_masks_and_verdicts(self):
        # Each row supplies scores that realize a specific (R, V, C) pass mask.
        cases = {
            (1, 1, 1): (0.90, 0.90, 0.90, 0.90, 0.90),
            (1, 1, 0): (0.90, 0.90, 0.90, 0.90, 0.49),
            (1, 0, 1): (0.90, 0.90, 0.10, 0.90, 0.90),
            (0, 1, 1): (0.10, 0.90, 0.90, 0.90, 0.90),
            (1, 0, 0): (0.90, 0.90, 0.10, 0.10, 0.10),
            (0, 1, 0): (0.10, 0.90, 0.90, 0.90, 0.10),
            (0, 0, 1): (0.10, 0.10, 0.10, 0.10, 0.90),
            (0, 0, 0): (0.10, 0.10, 0.10, 0.10, 0.10),
        }
        for mask, args in cases.items():
            with self.subTest(mask=mask):
                decision = evaluate_scores(*args)
                self.assertEqual(decision.mask, mask)
                expected_verdict = (
                    "good" if mask == (1, 1, 1) else "bad" if mask == (0, 0, 0) else "middle"
                )
                self.assertEqual(decision.verdict, expected_verdict)
                self.assertEqual(decision.in_subset("R"), bool(mask[0]))
                self.assertEqual(decision.in_subset("V"), bool(mask[1]))
                self.assertEqual(decision.in_subset("C"), bool(mask[2]))
                self.assertEqual(decision.in_subset("RV"), bool(mask[0] and mask[1]))
                self.assertEqual(decision.in_subset("RC"), bool(mask[0] and mask[2]))
                self.assertEqual(decision.in_subset("VC"), bool(mask[1] and mask[2]))
                self.assertEqual(decision.in_subset("RVC"), mask == (1, 1, 1))
                self.assertEqual(decision.in_subset("Full"), True)

    def test_nonfinite_and_invalid_scores_rejected(self):
        good = [0.90, 0.90, 0.90, 0.90, 0.90]
        bad_values = ["NaN", "nan", "inf", "-inf", "Infinity", "", "abc", "-0.0001", "1.0001", None, True]
        for field_index in range(5):
            for bad in bad_values:
                args = list(good)
                args[field_index] = bad
                with self.subTest(field=field_index, value=bad):
                    with self.assertRaises(ScoreError):
                        evaluate_scores(*args)

    def test_threshold_validation(self):
        Thresholds()  # defaults
        Thresholds(0.0, 0.0, 0.0, 0.0, 0.0)
        Thresholds(1.0, 1.0, 1.0, 1.0, 1.0)
        invalid = [
            {"r_pcr_min": float("nan")},
            {"r_pcr_min": float("inf")},
            {"r_q_min": -0.01},
            {"v_pcr_min": 1.01},
            {"v_q_min": ""},
            {"c_pcr_min": True},
        ]
        for kwargs in invalid:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(DataFormatError):
                    Thresholds(**kwargs)

    def test_custom_thresholds_edges(self):
        thresholds = Thresholds(0.75, 0.80, 0.70, 0.65, 0.55)
        decision = evaluate_scores(0.75, 0.80, 0.70, 0.65, 0.55, thresholds=thresholds)
        self.assertEqual(decision.verdict, "good")
        decision_below = evaluate_scores(0.75, 0.79999, 0.70, 0.65, 0.55, thresholds=thresholds)
        self.assertEqual(decision_below.mask, (0, 1, 1))


class ReconstructionTests(unittest.TestCase):
    def setUp(self):
        self.class_counts = {
            "normal": {
                (0, 0, 0): 2,
                (0, 0, 1): 3,
                (0, 1, 0): 5,
                (0, 1, 1): 7,
                (1, 0, 0): 11,
                (1, 0, 1): 13,
                (1, 1, 0): 17,
                (1, 1, 1): 19,
            },
            "benign": {
                (0, 0, 0): 1,
                (0, 0, 1): 2,
                (0, 1, 0): 4,
                (0, 1, 1): 8,
                (1, 0, 0): 16,
                (1, 0, 1): 32,
                (1, 1, 0): 64,
                (1, 1, 1): 128,
            },
            "malignant": {
                (0, 0, 0): 10,
                (0, 0, 1): 20,
                (0, 1, 0): 30,
                (0, 1, 1): 40,
                (1, 0, 0): 50,
                (1, 0, 1): 60,
                (1, 1, 0): 70,
                (1, 1, 1): 80,
            },
        }

    def test_subset_intersections_and_class_counts(self):
        rec = reconstruct_from_mask_counts(self.class_counts)
        self.assertEqual(rec.total, 692)
        self.assertEqual(
            rec.subset_counts,
            {
                "Full": 692,
                "R": 560,
                "V": 472,
                "C": 412,
                "RV": 378,
                "RC": 332,
                "VC": 282,
                "RVC": 227,
            },
        )
        self.assertEqual(
            rec.subset_class_counts["R"],
            {"normal": 60, "benign": 240, "malignant": 260},
        )
        self.assertEqual(
            rec.subset_class_counts["RVC"],
            {"normal": 19, "benign": 128, "malignant": 80},
        )
        self.assertEqual(
            rec.class_totals,
            {"normal": 77, "benign": 255, "malignant": 360},
        )
        self.assertEqual(
            rec.verdict_counts,
            {"good": 227, "middle": 452, "bad": 13},
        )
        self.assertEqual(
            rec.verdict_by_class,
            {
                "normal": {"good": 19, "middle": 56, "bad": 2},
                "benign": {"good": 128, "middle": 126, "bad": 1},
                "malignant": {"good": 80, "middle": 270, "bad": 10},
            },
        )
        self.assertEqual(rec.subset_counts["RVC"], rec.verdict_counts["good"])
        self.assertEqual(
            sum(rec.subset_counts[s] for s in ("RVC",)) + rec.verdict_counts["middle"] + rec.verdict_counts["bad"],
            rec.total,
        )
        for subset in rec.subset_counts:
            self.assertEqual(
                sum(rec.subset_class_counts[subset].values()),
                rec.subset_counts[subset],
            )

    def test_mask_rows_round_trip_and_alias_classes(self):
        rec = reconstruct_from_mask_counts(self.class_counts)
        rows = rec.mask_rows()
        self.assertEqual(len(rows), 24)
        rec2 = reconstruct_from_mask_rows(rows)
        self.assertEqual(rec2.to_dict(), rec.to_dict())

        aliased = {
            "body_of_stomach_normal": self.class_counts["normal"],
            "Benign_lesions": self.class_counts["benign"],
            "Malignant_lesions": self.class_counts["malignant"],
        }
        rec_alias = reconstruct_from_mask_counts(aliased)
        self.assertEqual(rec_alias.to_dict(), rec.to_dict())

    def test_invalid_mask_counts_rejected(self):
        rec = reconstruct_from_mask_counts(self.class_counts)
        # Missing mask row
        incomplete = {k: dict(v) for k, v in self.class_counts.items()}
        del incomplete["normal"][(0, 0, 0)]
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_counts(incomplete)
        # Missing class
        missing_class = {k: dict(v) for k, v in self.class_counts.items() if k != "benign"}
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_counts(missing_class)
        # Unknown class
        unknown_class = {**self.class_counts, "other": dict(self.class_counts["normal"])}
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_counts(unknown_class)
        # Negative count
        negative = {k: dict(v) for k, v in self.class_counts.items()}
        negative["normal"][(0, 0, 0)] = -1
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_counts(negative)
        # Invalid bit
        bad_bit = {k: dict(v) for k, v in self.class_counts.items()}
        bad_bit["normal"][(0, 0, 2)] = 1
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_counts(bad_bit)
        # Duplicate rows in row table
        rows = rec.mask_rows()
        rows.append(dict(rows[0]))
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_rows(rows)
        # Missing field in row table
        bad_rows = [dict(row) for row in rec.mask_rows()]
        del bad_rows[0]["count"]
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_rows(bad_rows)
        # Missing mask rows in row table
        with self.assertRaises(DataFormatError):
            reconstruct_from_mask_rows(rec.mask_rows()[:-1])

    def test_compare_expected_counts_reports_mismatch(self):
        rec = reconstruct_from_mask_counts(self.class_counts)
        problems = compare_expected_counts(rec)
        self.assertTrue(problems)
        self.assertTrue(any("Full" in item for item in problems))


if __name__ == "__main__":
    unittest.main()
