"""三方共识命令行接口（仅标准库）。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (
    CLASSES,
    SUBSETS,
    ConsensusError,
    Reconstruction,
    Thresholds,
    ValidationError,
    compare_expected_counts,
)
from .membership import REQUIRED_SCORE_FIELDS, run_membership
from .tables import (
    DEFAULT_DATA_DIR,
    DEFAULT_MASK_TABLE,
    SUBSET_CLASS_COUNTS_FIELDS,
    atomic_write_text,
    reconstruct_from_table_file,
    render_csv,
)
from .validation import validate_release_data


def _configure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def _format_table(
    reconstruction: Reconstruction,
    source: str,
    verify_checked: bool,
    verify_passed: bool,
) -> str:
    lines: list[str] = []
    lines.append("三方共识子集重建")
    lines.append(f"聚合表: {source}")
    lines.append(f"总样本数 (Full): {reconstruction.total}")
    lines.append("")
    lines.append("子集计数:")
    for subset in SUBSETS:
        lines.append(f"  {subset:<5} {reconstruction.subset_counts[subset]:>6}")
    lines.append("")
    lines.append("三方判定:")
    verdict_labels = {
        "good": "全通过 (=RVC)",
        "middle": "部分通过",
        "bad": "全未通过",
    }
    for key in ("good", "middle", "bad"):
        lines.append(
            f"  {key:<7} {reconstruction.verdict_counts[key]:>6}  {verdict_labels[key]}"
        )
    lines.append("")
    lines.append("类别计数 (subset × class):")
    lines.append(
        f"  {'subset':<6} {'normal':>8} {'benign':>8} {'malignant':>10} {'total':>8}"
    )
    for subset in SUBSETS:
        counts = reconstruction.subset_class_counts[subset]
        lines.append(
            f"  {subset:<6} {counts['normal']:>8} {counts['benign']:>8} "
            f"{counts['malignant']:>10} {reconstruction.subset_counts[subset]:>8}"
        )
    lines.append("")
    lines.append("联合掩码计数 (R, V, C):")
    lines.append(f"  {'class':<10} {'R':>2} {'V':>2} {'C':>2} {'count':>8}")
    for row in reconstruction.mask_rows():
        lines.append(
            f"  {row['class']:<10} {row['r_pass']:>2} {row['v_pass']:>2} "
            f"{row['c_pass']:>2} {row['count']:>8}"
        )
    if verify_checked:
        lines.append("")
        lines.append("历史预期校验: PASS" if verify_passed else "历史预期校验: FAIL")
    return "\n".join(lines) + "\n"


def _subset_csv(reconstruction: Reconstruction) -> str:
    rows = []
    for subset in SUBSETS:
        counts = reconstruction.subset_class_counts[subset]
        rows.append(
            {
                "subset": subset,
                "normal": counts["normal"],
                "benign": counts["benign"],
                "malignant": counts["malignant"],
                "total": reconstruction.subset_counts[subset],
            }
        )
    return render_csv(rows, SUBSET_CLASS_COUNTS_FIELDS)


def cmd_reconstruct(args: argparse.Namespace) -> int:
    table_path = Path(args.table)
    reconstruction = reconstruct_from_table_file(table_path)
    is_default_table = table_path.resolve() == DEFAULT_MASK_TABLE.resolve()
    verify_defaults = bool(args.verify_defaults or is_default_table)
    problems = compare_expected_counts(reconstruction) if verify_defaults else []
    if problems:
        raise ValidationError(problems)

    if args.format == "json":
        payload: dict[str, object] = {
            "schema_version": 1,
            "source_table": str(table_path),
            "expected_validation": {
                "checked": verify_defaults,
                "passed": True if verify_defaults else None,
                "problems": [],
            },
            **reconstruction.to_dict(),
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    elif args.format == "csv":
        text = _subset_csv(reconstruction)
    else:
        text = _format_table(
            reconstruction,
            str(table_path),
            verify_checked=verify_defaults,
            verify_passed=True,
        )

    if args.out is not None:
        atomic_write_text(args.out, text)
    else:
        sys.stdout.write(text)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    result = validate_release_data(args.data_dir)
    if args.json_output:
        sys.stdout.write(
            json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        )
        return 0 if result["ok"] else 1

    directory = Path(args.data_dir) if args.data_dir is not None else DEFAULT_DATA_DIR
    sys.stdout.write("三方共识发布数据校验\n")
    sys.stdout.write(f"数据目录: {directory}\n")
    for check in result["checks"]:
        sys.stdout.write(f"[PASS] {check}\n")
    problems = result["problems"]
    for problem in problems:
        sys.stderr.write(f"[FAIL] {problem}\n")
    if result["ok"]:
        reconstruction = result.get("reconstruction")
        if isinstance(reconstruction, dict):
            subset_counts = reconstruction.get("subset_counts", {})
            verdict_counts = reconstruction.get("verdict_counts", {})
            if isinstance(subset_counts, dict):
                sys.stdout.write(
                    "子集计数: "
                    + ", ".join(f"{name}={subset_counts.get(name)}" for name in SUBSETS)
                    + "\n"
                )
            if isinstance(verdict_counts, dict):
                sys.stdout.write(
                    "三方判定: "
                    + ", ".join(
                        f"{key}={verdict_counts.get(key)}"
                        for key in ("good", "middle", "bad")
                    )
                    + "\n"
                )
        sys.stdout.write("结果: PASS\n")
        return 0
    sys.stderr.write(f"结果: FAIL ({len(problems)} 个问题)\n")
    return 1


def cmd_membership(args: argparse.Namespace) -> int:
    thresholds = Thresholds(
        r_pcr_min=args.r_pcr_min,
        r_q_min=args.r_q_min,
        v_pcr_min=args.v_pcr_min,
        v_q_min=args.v_q_min,
        c_pcr_min=args.c_pcr_min,
    )
    summary = run_membership(
        args.scores,
        args.out,
        aggregate_out=args.aggregate_out,
        thresholds=thresholds,
    )
    sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="three-way-consensus",
        description=(
            "三方共识：从聚合联合掩码表重建 R/V/C/RV/RC/VC/RVC，"
            "或本地处理研究者私有分数生成逐样本成员资格。"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    reconstruct = subparsers.add_parser(
        "reconstruct",
        help="从联合掩码聚合表重建子集、类别与 good/middle/bad 计数",
        description=(
            "R/V 通过 = pcr>=0.60 且 q>=0.60（等价于历史 grade ∈ {A,B,C}）；"
            "C 通过 = pcr>=0.50。"
        ),
    )
    reconstruct.add_argument(
        "--table",
        type=Path,
        default=DEFAULT_MASK_TABLE,
        help="class × (r_pass,v_pass,c_pass) × count 的聚合表路径",
    )
    reconstruct.add_argument(
        "--format",
        choices=("table", "json", "csv"),
        default="table",
        help="输出格式（默认 table；csv 为 subset × class 计数）",
    )
    reconstruct.add_argument("--out", type=Path, default=None, help="输出文件；省略则打印到标准输出")
    reconstruct.add_argument(
        "--verify-defaults",
        action="store_true",
        help="强制与历史预期计数核对（使用默认聚合表时自动启用）",
    )
    reconstruct.set_defaults(func=cmd_reconstruct)

    validate = subparsers.add_parser(
        "validate",
        help="校验发布数据包（哈希、重建计数、类别表、受控汇总与 provenance）",
    )
    validate.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="数据目录（默认使用发布包 data/）",
    )
    validate.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="以 JSON 输出校验结果",
    )
    validate.set_defaults(func=cmd_validate)

    membership = subparsers.add_parser(
        "membership",
        help="本地读取研究者私有分数 CSV，输出逐样本成员资格与安全聚合摘要",
        description=(
            "输入 CSV 必须含列: "
            + ", ".join(REQUIRED_SCORE_FIELDS)
            + "；分数须为 [0,1] 内有限值。逐样本输出仅供研究者本地使用。"
        ),
    )
    membership.add_argument("--scores", type=Path, required=True, help="本地私有分数 CSV")
    membership.add_argument("--out", type=Path, required=True, help="逐样本成员资格输出 CSV")
    membership.add_argument(
        "--aggregate-out",
        type=Path,
        default=None,
        help="可选：安全聚合摘要 JSON 输出路径（不含样本 ID）",
    )
    defaults = Thresholds()
    membership.add_argument("--r-pcr-min", type=float, default=defaults.r_pcr_min)
    membership.add_argument("--r-q-min", type=float, default=defaults.r_q_min)
    membership.add_argument("--v-pcr-min", type=float, default=defaults.v_pcr_min)
    membership.add_argument("--v-q-min", type=float, default=defaults.v_q_min)
    membership.add_argument("--c-pcr-min", type=float, default=defaults.c_pcr_min)
    membership.set_defaults(func=cmd_membership)

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ValidationError as exc:
        sys.stderr.write(f"错误: {exc}\n")
        return 1
    except (ConsensusError, OSError) as exc:
        sys.stderr.write(f"错误: {exc}\n")
        return 1
