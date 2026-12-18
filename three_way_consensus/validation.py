"""发布数据包的一致性与安全汇总校验。"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .core import (
    CLASSES,
    EXPECTED_CLASS_COUNTS,
    EXPECTED_SUBSET_COUNTS,
    EXPECTED_VERDICT_COUNTS,
    SUBSETS,
    DataFormatError,
    Thresholds,
    compare_expected_counts,
)
from .tables import (
    DEFAULT_DATA_DIR,
    load_controlled_summary,
    load_subset_class_counts,
    load_verdict_by_class,
    reconstruct_from_table_file,
    sha256_file,
    verify_sha256sums,
)


# (origin, experiment, model, subset_type, accuracy_mean, macro_f1_mean)
EXPECTED_CONTROLLED_CONDITIONS = (
    (
        "controlled_new",
        "A",
        "resnet34",
        "Full",
        0.8633879781420766,
        0.8656789969316344,
    ),
    (
        "controlled_new",
        "A",
        "resnet34",
        "RC",
        0.903129657228018,
        0.9044778857208288,
    ),
    (
        "controlled_new",
        "A",
        "resnet34",
        "RVC",
        0.9001490312965723,
        0.9009593545169525,
    ),
    (
        "controlled_new",
        "B",
        "resnet34",
        "RandomFull2880",
        0.8383838383838385,
        0.8371936699296589,
    ),
    (
        "controlled_new",
        "C",
        "resnet34",
        "RandomRC2880",
        0.9011425732737207,
        0.9025818636896626,
    ),
    (
        "legacy_locked",
        "legacy",
        "resnet34",
        "Full",
        0.8748137108792847,
        0.8763601745223698,
    ),
    (
        "legacy_locked",
        "legacy",
        "resnet34",
        "RVC",
        0.8996522603079979,
        0.9011153229879322,
    ),
    (
        "september_consensus_reference",
        "reference",
        "resnet34",
        "RC",
        0.9110779930452062,
        0.9123901396613471,
    ),
)

NUMERIC_SUMMARY_FIELDS = tuple(
    field
    for field in (
        "n_runs",
        "n_subset_draws",
        "sample_std_ddof",
        "accuracy_mean",
        "accuracy_std",
        "macro_precision_mean",
        "macro_precision_std",
        "macro_recall_mean",
        "macro_recall_std",
        "macro_f1_mean",
        "macro_f1_std",
        "weighted_f1_mean",
        "weighted_f1_std",
        "macro_auroc_ovr_mean",
        "macro_auroc_ovr_std",
    )
)


def _validate_controlled_summary(
    rows: list[dict[str, str]], problems: list[str], checks: list[str]
) -> None:
    if len(rows) != 20:
        problems.append(f"受控验证汇总表应有 20 行，实际 {len(rows)} 行")
        return
    checks.append("受控验证汇总表: 20 行安全聚合值，列集合仅含汇总字段")

    numeric_ok = True
    for row_number, row in enumerate(rows, start=2):
        for field in NUMERIC_SUMMARY_FIELDS:
            raw = row[field].strip()
            try:
                value = float(raw)
            except ValueError:
                problems.append(
                    f"受控验证汇总表第 {row_number} 行 {field} 不是数值: {raw!r}"
                )
                numeric_ok = False
                continue
            if not math.isfinite(value):
                problems.append(
                    f"受控验证汇总表第 {row_number} 行 {field} 非有限值: {raw!r}"
                )
                numeric_ok = False
    if numeric_ok:
        checks.append("受控验证汇总表: 所有 mean/std 数值均为有限值")

    for origin, experiment, model, subset_type, accuracy, macro_f1 in EXPECTED_CONTROLLED_CONDITIONS:
        matches = [
            row
            for row in rows
            if row["aggregation_level"].strip() == "condition"
            and row["origin"].strip() == origin
            and row["experiment"].strip() == experiment
            and row["model"].strip() == model
            and row["subset_type"].strip() == subset_type
        ]
        if len(matches) != 1:
            problems.append(
                "受控验证汇总表条件行不唯一/缺失: "
                f"origin={origin}, experiment={experiment}, model={model}, "
                f"subset_type={subset_type} (matches={len(matches)})"
            )
            continue
        row = matches[0]
        try:
            actual_accuracy = float(row["accuracy_mean"])
            actual_macro_f1 = float(row["macro_f1_mean"])
        except ValueError:
            problems.append(
                f"受控验证汇总表条件行数值无效: {origin}/{experiment}/{subset_type}"
            )
            continue
        if abs(actual_accuracy - accuracy) > 1e-9:
            problems.append(
                f"受控验证汇总表 accuracy_mean 不匹配 "
                f"{origin}/{experiment}/{subset_type}: "
                f"actual={actual_accuracy}, expected={accuracy}"
            )
        if abs(actual_macro_f1 - macro_f1) > 1e-9:
            problems.append(
                f"受控验证汇总表 macro_f1_mean 不匹配 "
                f"{origin}/{experiment}/{subset_type}: "
                f"actual={actual_macro_f1}, expected={macro_f1}"
            )
    checks.append("受控验证汇总表: 关键受控/历史/参考条件值核对通过")


def validate_release_data(data_dir: Path | str | None = None) -> dict[str, object]:
    """校验整套发布数据，返回 ok/problems/checks/reconstruction。"""
    directory = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
    problems: list[str] = []
    checks: list[str] = []
    reconstruction_dict: dict[str, object] | None = None

    required_files = (
        "joint_pass_masks.csv",
        "subset_class_counts.csv",
        "verdict_by_class.csv",
        "controlled_summary_by_condition.csv",
        "provenance.json",
        "SHA256SUMS",
    )
    missing = [name for name in required_files if not (directory / name).is_file()]
    for name in missing:
        problems.append(f"缺少发布数据文件: {name}")

    # 1. 本地文件哈希清单
    if (directory / "SHA256SUMS").is_file():
        hash_problems = verify_sha256sums(directory)
        if hash_problems:
            problems.extend(hash_problems)
        else:
            checks.append("SHA256SUMS: 所有列出的数据文件哈希一致")

    # 2. 联合掩码表重建与历史预期计数
    reconstruction = None
    mask_path = directory / "joint_pass_masks.csv"
    if mask_path.is_file():
        try:
            reconstruction = reconstruct_from_table_file(mask_path)
        except DataFormatError as exc:
            problems.append(f"联合掩码表解析失败: {exc}")
        else:
            problems.extend(compare_expected_counts(reconstruction))
            if not compare_expected_counts(reconstruction):
                checks.append(
                    "联合掩码表: 3 类 × 8 掩码 = 24 行，重建计数与历史预期完全一致"
                )
            reconstruction_dict = reconstruction.to_dict()

    # 3. subset × class 计数表
    subset_path = directory / "subset_class_counts.csv"
    if reconstruction is not None and subset_path.is_file():
        try:
            subset_table = load_subset_class_counts(subset_path)
        except DataFormatError as exc:
            problems.append(f"subset_class_counts.csv 解析失败: {exc}")
        else:
            subset_ok = True
            for subset in SUBSETS:
                expected_row = {
                    **reconstruction.subset_class_counts[subset],
                    "total": reconstruction.subset_counts[subset],
                }
                if subset_table[subset] != expected_row:
                    problems.append(
                        f"subset_class_counts.csv 子集 {subset} 不匹配: "
                        f"actual={subset_table[subset]}, expected={expected_row}"
                    )
                    subset_ok = False
            if subset_ok:
                checks.append("subset_class_counts.csv: 8 个子集类别计数与联合掩码重建一致")

    # 4. verdict × class 计数表
    verdict_path = directory / "verdict_by_class.csv"
    if reconstruction is not None and verdict_path.is_file():
        try:
            verdict_table = load_verdict_by_class(verdict_path)
        except DataFormatError as exc:
            problems.append(f"verdict_by_class.csv 解析失败: {exc}")
        else:
            verdict_ok = True
            for class_name in CLASSES:
                expected_row = {
                    **reconstruction.verdict_by_class[class_name],
                    "total": reconstruction.class_totals[class_name],
                }
                if verdict_table[class_name] != expected_row:
                    problems.append(
                        f"verdict_by_class.csv 类别 {class_name} 不匹配: "
                        f"actual={verdict_table[class_name]}, expected={expected_row}"
                    )
                    verdict_ok = False
            expected_total = {
                **reconstruction.verdict_counts,
                "total": reconstruction.total,
            }
            if verdict_table["total"] != expected_total:
                problems.append(
                    f"verdict_by_class.csv total 行不匹配: "
                    f"actual={verdict_table['total']}, expected={expected_total}"
                )
                verdict_ok = False
            if verdict_ok:
                checks.append(
                    "verdict_by_class.csv: good/middle/bad 类别与合计计数一致"
                )

    # 5. 受控验证汇总表
    controlled_path = directory / "controlled_summary_by_condition.csv"
    if controlled_path.is_file():
        try:
            controlled_rows = load_controlled_summary(controlled_path)
        except DataFormatError as exc:
            problems.append(f"controlled_summary_by_condition.csv 解析失败: {exc}")
        else:
            _validate_controlled_summary(controlled_rows, problems, checks)

    # 6. provenance.json 与本地安全汇总核对
    provenance_path = directory / "provenance.json"
    if provenance_path.is_file():
        try:
            provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append(f"provenance.json 解析失败: {exc}")
        else:
            if not isinstance(provenance, dict):
                problems.append("provenance.json 顶层必须是 JSON 对象")
            else:
                provenance_ok = True
                if provenance.get("schema_version") != 1:
                    problems.append("provenance.json schema_version 必须为 1")
                    provenance_ok = False
                expected_block = provenance.get("expected", {})
                if not isinstance(expected_block, dict):
                    problems.append("provenance.json 缺少 expected 对象")
                    provenance_ok = False
                else:
                    if expected_block.get("subset_counts") != EXPECTED_SUBSET_COUNTS:
                        problems.append("provenance.json expected.subset_counts 与历史预期不一致")
                        provenance_ok = False
                    if expected_block.get("verdict_counts") != EXPECTED_VERDICT_COUNTS:
                        problems.append("provenance.json expected.verdict_counts 与历史预期不一致")
                        provenance_ok = False
                    if expected_block.get("class_counts") != EXPECTED_CLASS_COUNTS:
                        problems.append("provenance.json expected.class_counts 与历史预期不一致")
                        provenance_ok = False
                if provenance.get("thresholds") != Thresholds().to_dict():
                    problems.append("provenance.json thresholds 与默认阈值不一致")
                    provenance_ok = False
                sources = provenance.get("sources", {})
                if not isinstance(sources, dict):
                    problems.append("provenance.json 缺少 sources 对象")
                    provenance_ok = False
                else:
                    summary_source = sources.get("controlled_summary_csv", {})
                    expected_remote_hash = (
                        summary_source.get("sha256")
                        if isinstance(summary_source, dict)
                        else None
                    )
                    if not isinstance(expected_remote_hash, str) or len(expected_remote_hash) != 64:
                        problems.append("provenance.json 缺少受控验证汇总表来源哈希")
                        provenance_ok = False
                    elif controlled_path.is_file():
                        local_hash = sha256_file(controlled_path)
                        if local_hash.lower() != expected_remote_hash.lower():
                            problems.append(
                                "controlled_summary_by_condition.csv 本地哈希与 "
                                "provenance.json 远端来源哈希不一致: "
                                f"local={local_hash}, remote={expected_remote_hash.lower()}"
                            )
                            provenance_ok = False
                    aggregation = provenance.get("server_side_aggregation", {})
                    if not isinstance(aggregation, dict):
                        problems.append("provenance.json 缺少 server_side_aggregation 对象")
                        provenance_ok = False
                    elif aggregation.get("row_level_data_exported") is not False:
                        problems.append("provenance.json 必须声明 row_level_data_exported=false")
                        provenance_ok = False
                    privacy = provenance.get("privacy", {})
                    if not isinstance(privacy, dict) or not privacy:
                        problems.append("provenance.json 缺少 privacy 声明")
                        provenance_ok = False
                    elif any(value is not False for value in privacy.values()):
                        problems.append("provenance.json privacy 声明必须全部为 false")
                        provenance_ok = False
                if provenance_ok:
                    checks.append(
                        "provenance.json: 来源哈希、阈值、预期计数、安全声明与本地数据一致"
                    )

    return {
        "ok": not problems,
        "problems": problems,
        "checks": checks,
        "reconstruction": reconstruction_dict,
    }
