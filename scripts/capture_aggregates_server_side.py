#!/usr/bin/env python3
"""在服务端只读连接三份 grading CSV，仅输出安全聚合计数。

输入（历史 schema，仅读取必要列）:
  R/V: sample_id, image_path, pred_correct_rate, mean_confidence, 可选 grade / true_label
  C  : sample_id, image_path, cufit_lpm_correct_rate, 可选 subclass

规则:
  R 通过 = pred_correct_rate >= 0.60 且 mean_confidence >= 0.60
  V 通过 = pred_correct_rate >= 0.60 且 mean_confidence >= 0.60
  C 通过 = cufit_lpm_correct_rate >= 0.50

输出仅含 class × (r_pass, v_pass, c_pass) 计数、subset × class 计数、
verdict × class 计数与聚合元数据；绝不输出 sample_id、患者、逐图分数或逐图路径。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence


CLASSES = ("normal", "benign", "malignant")
CLASS_BY_DIR = {
    "body_of_stomach_normal": "normal",
    "Benign_lesions": "benign",
    "Malignant_lesions": "malignant",
}
CLASS_BY_LABEL = {0: "benign", 1: "malignant", 2: "normal"}
SUBSETS = ("Full", "R", "V", "C", "RV", "RC", "VC", "RVC")
SUBSET_SELECTORS = {
    "Full": (),
    "R": (0,),
    "V": (1,),
    "C": (2,),
    "RV": (0, 1),
    "RC": (0, 2),
    "VC": (1, 2),
    "RVC": (0, 1, 2),
}
MASK_ORDER = tuple(
    (r, v, c) for r in (0, 1) for v in (0, 1) for c in (0, 1)
)

EXPECTED_SUBSET_COUNTS = {
    "Full": 4977,
    "R": 3500,
    "V": 3474,
    "C": 3749,
    "RV": 3103,
    "RC": 3141,
    "VC": 3115,
    "RVC": 2880,
}
EXPECTED_VERDICT_COUNTS = {"good": 2880, "middle": 1364, "bad": 733}
EXPECTED_CLASS_COUNTS = {
    "Full": {"normal": 1578, "benign": 2136, "malignant": 1263},
    "R": {"normal": 1405, "benign": 1458, "malignant": 637},
    "V": {"normal": 1420, "benign": 1415, "malignant": 639},
    "C": {"normal": 1431, "benign": 1476, "malignant": 842},
    "RV": {"normal": 1346, "benign": 1255, "malignant": 502},
    "RC": {"normal": 1349, "benign": 1234, "malignant": 558},
    "VC": {"normal": 1345, "benign": 1210, "malignant": 560},
    "RVC": {"normal": 1303, "benign": 1114, "malignant": 463},
}
EXPECTED_HASHES = {
    "R": "50f179e99e183f54bccdb910d0b3d141b2ee7237fb7a09ff017e42f358485deb",
    "V": "ab6b3e8537599ed391ce5801d174c9c726ff79d6224466adf473f31c5fd18271",
    "C": "fd334915e9c296896c796e2874503fb891ed445b2aa9f202c4b367613ebcadd8",
}

MASK_FIELDS = ("class", "r_pass", "v_pass", "c_pass", "count")
SUBSET_FIELDS = ("subset", "normal", "benign", "malignant", "total")
VERDICT_FIELDS = ("class", "good", "middle", "bad", "total")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _class_from_image_path(image_path: str) -> str:
    parts = image_path.strip().replace("\\", "/").split("/")
    if len(parts) < 2:
        raise ValueError("image_path 缺少类别父目录")
    parent = parts[-2]
    if parent not in CLASS_BY_DIR:
        raise ValueError(f"无法识别 image_path 的类别父目录: {parent!r}")
    return CLASS_BY_DIR[parent]


def _unit_score(raw: str, field: str, line_number: int) -> float:
    text = raw.strip()
    if not text:
        raise ValueError(f"第 {line_number} 行 {field} 为空")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"第 {line_number} 行 {field} 不是数值") from exc
    if not math.isfinite(value) or value < 0.0 or value > 1.0:
        raise ValueError(f"第 {line_number} 行 {field} 必须是 [0,1] 内有限值")
    return value


def _open_reader(path: Path, required: Sequence[str]):
    handle = path.open("r", encoding="utf-8-sig", newline="")
    reader = csv.DictReader(handle)
    if reader.fieldnames is None:
        handle.close()
        raise ValueError(f"{path}: 缺少表头")
    fieldnames = list(reader.fieldnames)
    if any(name is None for name in fieldnames) or len(fieldnames) != len(set(fieldnames)):
        handle.close()
        raise ValueError(f"{path}: 表头为空、重复或含空列名")
    missing = [name for name in required if name not in fieldnames]
    if missing:
        handle.close()
        raise ValueError(f"{path}: 缺少列 {missing}")
    return handle, reader


def load_rv(path: Path, name: str) -> tuple[dict[str, tuple[int, str]], dict[str, int]]:
    required = ("sample_id", "image_path", "pred_correct_rate", "mean_confidence")
    handle, reader = _open_reader(path, required)
    records: dict[str, tuple[int, str]] = {}
    mismatch = 0
    try:
        for line_number, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path}:{line_number}: 列数与表头不一致")
            sample_id = row["sample_id"].strip()
            if not sample_id:
                raise ValueError(f"{path}:{line_number}: sample_id 为空")
            if sample_id in records:
                raise ValueError(f"{path}:{line_number}: sample_id 重复")
            pcr = _unit_score(row["pred_correct_rate"], "pred_correct_rate", line_number)
            q = _unit_score(row["mean_confidence"], "mean_confidence", line_number)
            class_name = _class_from_image_path(row["image_path"])
            label_column = row.get("true_label")
            if label_column is not None and label_column.strip() != "":
                try:
                    label = int(label_column)
                except ValueError as exc:
                    raise ValueError(f"{path}:{line_number}: true_label 非整数") from exc
                if CLASS_BY_LABEL.get(label) != class_name:
                    raise ValueError(f"{path}:{line_number}: true_label 与路径类别不一致")
            grade_column = row.get("grade")
            passed = (pcr >= 0.60 and q >= 0.60)
            if grade_column is not None and grade_column.strip() != "":
                grade = grade_column.strip().upper()
                if grade not in {"A", "B", "C", "D", "E"}:
                    raise ValueError(f"{path}:{line_number}: 未知 grade {grade!r}")
                if (grade in {"A", "B", "C"}) != passed:
                    mismatch += 1
            records[sample_id] = (int(passed), class_name)
    finally:
        handle.close()
    return records, {"equivalence_mismatch": mismatch}


def load_c(path: Path) -> dict[str, tuple[int, str]]:
    required = ("sample_id", "image_path", "cufit_lpm_correct_rate")
    handle, reader = _open_reader(path, required)
    records: dict[str, tuple[int, str]] = {}
    try:
        for line_number, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path}:{line_number}: 列数与表头不一致")
            sample_id = row["sample_id"].strip()
            if not sample_id:
                raise ValueError(f"{path}:{line_number}: sample_id 为空")
            if sample_id in records:
                raise ValueError(f"{path}:{line_number}: sample_id 重复")
            rate = _unit_score(row["cufit_lpm_correct_rate"], "cufit_lpm_correct_rate", line_number)
            class_name = _class_from_image_path(row["image_path"])
            records[sample_id] = (int(rate >= 0.50), class_name)
    finally:
        handle.close()
    return records


def compute_aggregates(
    r_path: Path,
    v_path: Path,
    c_path: Path,
    *,
    expect_historical: bool = False,
) -> dict[str, Any]:
    r_records, r_meta = load_rv(r_path, "R")
    v_records, v_meta = load_rv(v_path, "V")
    c_records = load_c(c_path)

    if expect_historical:
        for name, path in (("R", r_path), ("V", v_path), ("C", c_path)):
            actual_hash = _sha256_file(path)
            if actual_hash != EXPECTED_HASHES[name]:
                raise ValueError(
                    f"{name} 输入哈希与历史值不一致: actual={actual_hash}, "
                    f"expected={EXPECTED_HASHES[name]}"
                )
        if r_meta["equivalence_mismatch"] or v_meta["equivalence_mismatch"]:
            raise ValueError("grade ∈ {A,B,C} 与 pcr>=0.60 且 q>=0.60 存在不一致")

    ref = set(r_records)
    for name, ids in (("V", set(v_records)), ("C", set(c_records))):
        if ids != ref:
            raise ValueError(
                f"sample_id 集合不一致: R-only={len(ref - ids)}, {name}-only={len(ids - ref)}"
            )
    if not ref:
        raise ValueError("输入没有数据行")

    mask_counts = {
        class_name: {mask: 0 for mask in MASK_ORDER} for class_name in CLASSES
    }
    for sample_id in ref:
        r_pass, r_class = r_records[sample_id]
        v_pass, v_class = v_records[sample_id]
        c_pass, c_class = c_records[sample_id]
        if not (r_class == v_class == c_class):
            raise ValueError("三份输入的类别不一致")
        mask_counts[r_class][(r_pass, v_pass, c_pass)] += 1

    subset_counts = {subset: 0 for subset in SUBSETS}
    subset_class_counts = {
        subset: {class_name: 0 for class_name in CLASSES} for subset in SUBSETS
    }
    for class_name in CLASSES:
        for mask in MASK_ORDER:
            count = mask_counts[class_name][mask]
            for subset in SUBSETS:
                if all(mask[index] == 1 for index in SUBSET_SELECTORS[subset]):
                    subset_counts[subset] += count
                    subset_class_counts[subset][class_name] += count

    verdict_by_class: dict[str, dict[str, int]] = {}
    for class_name in CLASSES:
        good = mask_counts[class_name][(1, 1, 1)]
        bad = mask_counts[class_name][(0, 0, 0)]
        middle = sum(
            mask_counts[class_name][mask]
            for mask in MASK_ORDER
            if 0 < sum(mask) < 3
        )
        verdict_by_class[class_name] = {
            "good": good,
            "middle": middle,
            "bad": bad,
        }
    verdict_counts = {
        key: sum(verdict_by_class[class_name][key] for class_name in CLASSES)
        for key in ("good", "middle", "bad")
    }

    if expect_historical:
        if subset_counts != EXPECTED_SUBSET_COUNTS:
            raise ValueError(
                f"子集计数与历史预期不一致: actual={subset_counts}, "
                f"expected={EXPECTED_SUBSET_COUNTS}"
            )
        if verdict_counts != EXPECTED_VERDICT_COUNTS:
            raise ValueError(
                f"三方判定计数与历史预期不一致: actual={verdict_counts}, "
                f"expected={EXPECTED_VERDICT_COUNTS}"
            )
        if subset_class_counts != EXPECTED_CLASS_COUNTS:
            raise ValueError("subset × class 计数与历史预期不一致")

    mask_rows = [
        {
            "class": class_name,
            "r_pass": mask[0],
            "v_pass": mask[1],
            "c_pass": mask[2],
            "count": mask_counts[class_name][mask],
        }
        for class_name in CLASSES
        for mask in MASK_ORDER
    ]
    subset_rows = [
        {
            "subset": subset,
            "normal": subset_class_counts[subset]["normal"],
            "benign": subset_class_counts[subset]["benign"],
            "malignant": subset_class_counts[subset]["malignant"],
            "total": subset_counts[subset],
        }
        for subset in SUBSETS
    ]
    verdict_rows = []
    for class_name in CLASSES:
        entry = verdict_by_class[class_name]
        verdict_rows.append(
            {
                "class": class_name,
                "good": entry["good"],
                "middle": entry["middle"],
                "bad": entry["bad"],
                "total": sum(entry.values()),
            }
        )
    verdict_rows.append(
        {
            "class": "total",
            "good": verdict_counts["good"],
            "middle": verdict_counts["middle"],
            "bad": verdict_counts["bad"],
            "total": sum(verdict_counts.values()),
        }
    )

    metadata = {
        "row_counts": {
            "R": len(r_records),
            "V": len(v_records),
            "C": len(c_records),
        },
        "universe_equal": True,
        "unique_sample_ids_per_source": {
            "R": len(r_records),
            "V": len(v_records),
            "C": len(c_records),
        },
        "grade_abc_vs_pcr_q_mismatch": {
            "R": r_meta["equivalence_mismatch"],
            "V": v_meta["equivalence_mismatch"],
        },
        "input_sha256": {
            "R": _sha256_file(r_path),
            "V": _sha256_file(v_path),
            "C": _sha256_file(c_path),
        },
        "thresholds": {
            "r_pcr_min": 0.60,
            "r_q_min": 0.60,
            "v_pcr_min": 0.60,
            "v_q_min": 0.60,
            "c_pcr_min": 0.50,
        },
        "subset_counts": subset_counts,
        "verdict_counts": verdict_counts,
        "sum_joint_masks": sum(subset_class_counts["Full"].values()),
        "expected_historical_checked": bool(expect_historical),
        "row_level_data_exported": False,
    }
    return {
        "joint_pass_masks": mask_rows,
        "subset_class_counts": subset_rows,
        "verdict_by_class": verdict_rows,
        "metadata": metadata,
    }


def _render_csv(rows: Sequence[Mapping[str, object]], fieldnames: Sequence[str]) -> str:
    lines = [",".join(fieldnames)]
    for row in rows:
        lines.append(",".join(str(row[field]) for field in fieldnames))
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resnet-csv", type=Path, required=True)
    parser.add_argument("--vit-csv", type=Path, required=True)
    parser.add_argument("--cufit-csv", type=Path, required=True)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="可选：写出三份聚合 CSV 与 capture_metadata.json",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="把聚合结果作为 JSON 打印到标准输出（不写文件）",
    )
    parser.add_argument(
        "--expect-historical",
        action="store_true",
        help="核对历史输入哈希、预期子集/判定/类别计数",
    )
    args = parser.parse_args()
    if args.out_dir is None and not args.stdout:
        parser.error("必须指定 --stdout 和/或 --out-dir")

    bundle = compute_aggregates(
        args.resnet_csv,
        args.vit_csv,
        args.cufit_csv,
        expect_historical=args.expect_historical,
    )
    if args.out_dir is not None:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        payloads = {
            "joint_pass_masks.csv": _render_csv(bundle["joint_pass_masks"], MASK_FIELDS),
            "subset_class_counts.csv": _render_csv(
                bundle["subset_class_counts"], SUBSET_FIELDS
            ),
            "verdict_by_class.csv": _render_csv(
                bundle["verdict_by_class"], VERDICT_FIELDS
            ),
            "capture_metadata.json": json.dumps(
                bundle["metadata"], ensure_ascii=False, indent=2, sort_keys=True
            )
            + "\n",
        }
        for name, content in payloads.items():
            with (args.out_dir / name).open(
                "w", encoding="utf-8", newline=""
            ) as handle:
                handle.write(content)
    if args.stdout:
        print(json.dumps(bundle, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
