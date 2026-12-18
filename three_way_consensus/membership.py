"""研究者私有输入分数的本地成员判定。

该命令读取本地 CSV（含 sample_id 与各模型分数），仅在指定的本地输出路径写出
逐样本成员资格与聚合摘要；不访问网络，不把逐样本结果复制进本发布包。
"""

from __future__ import annotations

import csv
import json
import os
import uuid
from pathlib import Path

from .core import (
    CLASSES,
    DEFAULT_THRESHOLDS,
    MASK_ORDER,
    DataFormatError,
    SampleDecision,
    ScoreError,
    Thresholds,
    evaluate_scores,
    normalize_class,
    parse_score,
    reconstruct_from_mask_counts,
)
from .tables import atomic_write_text


REQUIRED_SCORE_FIELDS = (
    "sample_id",
    "class",
    "r_pcr",
    "r_q",
    "v_pcr",
    "v_q",
    "c_pcr",
)

MEMBERSHIP_OUTPUT_FIELDS = (
    "sample_id",
    "class",
    "r_pass",
    "v_pass",
    "c_pass",
    "pass_count",
    "verdict",
    "R",
    "V",
    "C",
    "RV",
    "RC",
    "VC",
    "RVC",
)

MEMBERSHIP_SUBSETS = ("R", "V", "C", "RV", "RC", "VC", "RVC")


def _decision_row(sample_id: str, class_name: str, decision: SampleDecision) -> dict[str, object]:
    row: dict[str, object] = {
        "sample_id": sample_id,
        "class": class_name,
        "r_pass": int(decision.r_pass),
        "v_pass": int(decision.v_pass),
        "c_pass": int(decision.c_pass),
        "pass_count": decision.pass_count,
        "verdict": decision.verdict,
    }
    for subset in MEMBERSHIP_SUBSETS:
        row[subset] = int(decision.in_subset(subset))
    return row


def run_membership(
    scores_path: os.PathLike[str] | str,
    out_path: os.PathLike[str] | str,
    *,
    aggregate_out: os.PathLike[str] | str | None = None,
    thresholds: Thresholds | None = None,
) -> dict[str, object]:
    """读取私有分数 CSV，写出逐样本成员 CSV，并返回安全聚合摘要。"""
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS
    if not isinstance(thresholds, Thresholds):
        raise TypeError("thresholds 必须是 Thresholds 实例")

    scores_file = Path(scores_path)
    out_file = Path(out_path)
    if not scores_file.is_file():
        raise DataFormatError(f"找不到私有分数文件: {scores_file}")

    resolved_scores = scores_file.resolve()
    resolved_out = out_file.resolve()
    if resolved_scores == resolved_out:
        raise DataFormatError("输入分数路径与输出成员路径不能相同")

    aggregate_file: Path | None = None
    if aggregate_out is not None:
        aggregate_file = Path(aggregate_out)
        resolved_aggregate = aggregate_file.resolve()
        if resolved_aggregate in (resolved_scores, resolved_out):
            raise DataFormatError("聚合摘要输出路径不能与输入或逐样本输出相同")

    mask_counts: dict[str, dict[tuple[int, int, int], int]] = {
        class_name: {mask: 0 for mask in MASK_ORDER} for class_name in CLASSES
    }
    seen_ids: set[str] = set()
    row_count = 0

    with scores_file.open("r", encoding="utf-8-sig", newline="") as in_handle:
        reader = csv.DictReader(in_handle)
        if reader.fieldnames is None:
            raise DataFormatError(f"{scores_file}: 缺少表头")
        fieldnames = list(reader.fieldnames)
        if any(name is None for name in fieldnames):
            raise DataFormatError(f"{scores_file}: 表头含空列名")
        if len(fieldnames) != len(set(fieldnames)):
            raise DataFormatError(f"{scores_file}: 表头存在重复列名")
        missing = [name for name in REQUIRED_SCORE_FIELDS if name not in fieldnames]
        if missing:
            raise DataFormatError(
                f"{scores_file}: 缺少列 {missing}；需要 {list(REQUIRED_SCORE_FIELDS)}"
            )

        out_file.parent.mkdir(parents=True, exist_ok=True)
        temp_path = (
            out_file.parent
            / f".{out_file.name}.tmp-{os.getpid()}-{uuid.uuid4().hex}"
        )
        handle = None
        replaced = False
        try:
            handle = temp_path.open("x", encoding="utf-8", newline="")
            writer = csv.DictWriter(
                handle,
                fieldnames=list(MEMBERSHIP_OUTPUT_FIELDS),
                lineterminator="\n",
                extrasaction="raise",
            )
            writer.writeheader()

            for line_number, row in enumerate(reader, start=2):
                if None in row:
                    raise DataFormatError(f"{scores_file}:{line_number}: 列数多于表头")
                if any(value is None for value in row.values()):
                    raise DataFormatError(f"{scores_file}:{line_number}: 列数少于表头")

                raw_sample_id = row["sample_id"]
                sample_id = (raw_sample_id or "").strip()
                if not sample_id:
                    raise DataFormatError(f"{scores_file}:{line_number}: sample_id 不能为空")
                if sample_id in seen_ids:
                    raise DataFormatError(
                        f"{scores_file}:{line_number}: sample_id 重复: {sample_id!r}"
                    )
                seen_ids.add(sample_id)

                try:
                    class_name = normalize_class(row["class"])
                except DataFormatError as exc:
                    raise DataFormatError(f"{scores_file}:{line_number}: {exc}") from exc

                try:
                    r_pcr = parse_score(row["r_pcr"], "r_pcr")
                    r_q = parse_score(row["r_q"], "r_q")
                    v_pcr = parse_score(row["v_pcr"], "v_pcr")
                    v_q = parse_score(row["v_q"], "v_q")
                    c_pcr = parse_score(row["c_pcr"], "c_pcr")
                except ScoreError as exc:
                    raise ScoreError(f"{scores_file}:{line_number}: {exc}") from exc

                decision = evaluate_scores(
                    r_pcr, r_q, v_pcr, v_q, c_pcr, thresholds=thresholds
                )
                mask_counts[class_name][decision.mask] += 1
                writer.writerow(_decision_row(sample_id, class_name, decision))
                row_count += 1

            if row_count == 0:
                raise DataFormatError(f"{scores_file}: 没有数据行")

            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            handle = None

            reconstruction = reconstruct_from_mask_counts(mask_counts)
            if reconstruction.total != row_count:
                raise DataFormatError("聚合总数与输入行数不一致")

            os.replace(temp_path, out_file)
            replaced = True
        finally:
            if handle is not None:
                handle.close()
            if not replaced:
                try:
                    temp_path.unlink()
                except FileNotFoundError:
                    pass

    summary: dict[str, object] = {
        "schema_version": 1,
        "input_rows": row_count,
        "thresholds": thresholds.to_dict(),
        **reconstruction.to_dict(),
    }
    if aggregate_file is not None:
        atomic_write_text(
            aggregate_file,
            json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )
    return summary
