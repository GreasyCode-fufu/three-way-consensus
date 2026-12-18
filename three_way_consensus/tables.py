"""聚合数据文件读写与严格格式校验（仅标准库）。"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import uuid
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .core import (
    CLASSES,
    MASK_TABLE_FIELDS,
    SUBSETS,
    DataFormatError,
    Reconstruction,
    parse_count,
    reconstruct_from_mask_rows,
)


REPO_ROOT = Path(__file__).resolve().parent.parent


def _resolve_default_data_dir() -> Path:
    override = os.environ.get("THREE_WAY_CONSENSUS_DATA")
    if override:
        return Path(override).expanduser().resolve()
    return REPO_ROOT / "data"


DEFAULT_DATA_DIR = _resolve_default_data_dir()
DEFAULT_MASK_TABLE = DEFAULT_DATA_DIR / "joint_pass_masks.csv"
DEFAULT_SUBSET_CLASS_COUNTS = DEFAULT_DATA_DIR / "subset_class_counts.csv"
DEFAULT_VERDICT_BY_CLASS = DEFAULT_DATA_DIR / "verdict_by_class.csv"
DEFAULT_CONTROLLED_SUMMARY = DEFAULT_DATA_DIR / "controlled_summary_by_condition.csv"
DEFAULT_PROVENANCE = DEFAULT_DATA_DIR / "provenance.json"
DEFAULT_SHA256SUMS = DEFAULT_DATA_DIR / "SHA256SUMS"

SUBSET_CLASS_COUNTS_FIELDS = ("subset", "normal", "benign", "malignant", "total")
VERDICT_BY_CLASS_FIELDS = ("class", "good", "middle", "bad", "total")

CONTROLLED_SUMMARY_FIELDS = (
    "aggregation_level",
    "origin",
    "experiment",
    "model",
    "subset_type",
    "subset_seed",
    "n_runs",
    "n_subset_draws",
    "sample_std_ddof",
    "independence_note",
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


def read_strict_csv(
    path: os.PathLike[str] | str,
    required_fields: Sequence[str],
    *,
    exact_header: bool = True,
) -> list[dict[str, str]]:
    """读取 CSV 并严格检查表头、重复列、缺列/多列与截断行。"""
    file_path = Path(path)
    required = list(required_fields)
    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise DataFormatError(f"{file_path}: 缺少表头")
            fieldnames = list(reader.fieldnames)
            if any(name is None for name in fieldnames):
                raise DataFormatError(f"{file_path}: 表头含空列名")
            if len(fieldnames) != len(set(fieldnames)):
                raise DataFormatError(f"{file_path}: 表头存在重复列名")
            missing = [name for name in required if name not in fieldnames]
            if missing:
                raise DataFormatError(f"{file_path}: 缺少列 {missing}")
            if exact_header:
                extra = [name for name in fieldnames if name not in required]
                if extra:
                    raise DataFormatError(f"{file_path}: 存在未允许的列 {extra}")
            rows: list[dict[str, str]] = []
            for line_number, row in enumerate(reader, start=2):
                if None in row:
                    raise DataFormatError(f"{file_path}:{line_number}: 列数多于表头")
                if any(value is None for value in row.values()):
                    raise DataFormatError(f"{file_path}:{line_number}: 列数少于表头")
                rows.append(row)
            return rows
    except OSError as exc:
        raise DataFormatError(f"无法读取 CSV {file_path}: {exc}") from exc


def reconstruct_from_table_file(path: os.PathLike[str] | str) -> Reconstruction:
    """读取联合掩码聚合表并重建全部子集计数。"""
    file_path = Path(path)
    rows = read_strict_csv(file_path, MASK_TABLE_FIELDS, exact_header=True)
    try:
        return reconstruct_from_mask_rows(rows)
    except DataFormatError as exc:
        raise DataFormatError(f"{file_path}: {exc}") from exc


def load_subset_class_counts(
    path: os.PathLike[str] | str,
) -> dict[str, dict[str, int]]:
    """读取并校验 subset × class 计数表（含 subset 的 total 列）。"""
    file_path = Path(path)
    rows = read_strict_csv(file_path, SUBSET_CLASS_COUNTS_FIELDS, exact_header=True)
    result: dict[str, dict[str, int]] = {}
    for row_number, row in enumerate(rows, start=2):
        subset = row["subset"].strip()
        if subset not in SUBSETS:
            raise DataFormatError(f"{file_path}:{row_number}: 未知子集 {subset!r}")
        if subset in result:
            raise DataFormatError(f"{file_path}:{row_number}: 重复子集 {subset}")
        counts = {
            class_name: parse_count(row[class_name], class_name)
            for class_name in CLASSES
        }
        total = parse_count(row["total"], "total")
        if sum(counts.values()) != total:
            raise DataFormatError(
                f"{file_path}:{row_number}: 子集 {subset} 类别计数之和 {sum(counts.values())} "
                f"!= total {total}"
            )
        result[subset] = {**counts, "total": total}
    missing = [subset for subset in SUBSETS if subset not in result]
    if missing:
        raise DataFormatError(f"{file_path}: 缺少子集 {missing}")
    return result


def load_verdict_by_class(
    path: os.PathLike[str] | str,
) -> dict[str, dict[str, int]]:
    """读取并校验 verdict × class 计数表（含 total 行）。"""
    file_path = Path(path)
    rows = read_strict_csv(file_path, VERDICT_BY_CLASS_FIELDS, exact_header=True)
    allowed = set(CLASSES) | {"total"}
    result: dict[str, dict[str, int]] = {}
    for row_number, row in enumerate(rows, start=2):
        class_name = row["class"].strip().lower()
        if class_name not in allowed:
            raise DataFormatError(
                f"{file_path}:{row_number}: 未知类别/汇总行 {row['class']!r}"
            )
        if class_name in result:
            raise DataFormatError(f"{file_path}:{row_number}: 重复行 {class_name}")
        good = parse_count(row["good"], "good")
        middle = parse_count(row["middle"], "middle")
        bad = parse_count(row["bad"], "bad")
        total = parse_count(row["total"], "total")
        if good + middle + bad != total:
            raise DataFormatError(
                f"{file_path}:{row_number}: good+middle+bad={good + middle + bad} "
                f"!= total {total}"
            )
        result[class_name] = {
            "good": good,
            "middle": middle,
            "bad": bad,
            "total": total,
        }
    missing = [name for name in (*CLASSES, "total") if name not in result]
    if missing:
        raise DataFormatError(f"{file_path}: 缺少行 {missing}")
    return result


def load_controlled_summary(
    path: os.PathLike[str] | str,
) -> list[dict[str, str]]:
    """读取受控验证聚合汇总表并检查其列集合只含安全汇总字段。"""
    file_path = Path(path)
    rows = read_strict_csv(file_path, CONTROLLED_SUMMARY_FIELDS, exact_header=True)
    return rows


def sha256_file(path: os.PathLike[str] | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_sha256sums(data_dir: os.PathLike[str] | str) -> list[str]:
    """检查 data_dir/SHA256SUMS 中列出的所有文件。返回问题列表。"""
    directory = Path(data_dir)
    checksum_path = directory / "SHA256SUMS"
    problems: list[str] = []
    try:
        lines = checksum_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [f"无法读取 {checksum_path}: {exc}"]
    seen: set[str] = set()
    for line_number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 1)
        if len(parts) != 2:
            problems.append(f"SHA256SUMS:{line_number}: 行格式错误")
            continue
        expected_hash, raw_name = parts
        file_name = raw_name.lstrip("*").strip()
        if (
            len(expected_hash) != 64
            or any(char not in "0123456789abcdefABCDEF" for char in expected_hash)
        ):
            problems.append(f"SHA256SUMS:{line_number}: 哈希格式错误")
            continue
        if (
            not file_name
            or Path(file_name).name != file_name
            or file_name in (".", "..")
        ):
            problems.append(f"SHA256SUMS:{line_number}: 仅允许当前目录文件名")
            continue
        if file_name in seen:
            problems.append(f"SHA256SUMS:{line_number}: 重复文件 {file_name}")
            continue
        seen.add(file_name)
        target = directory / file_name
        if not target.is_file():
            problems.append(f"SHA256SUMS: 缺少文件 {file_name}")
            continue
        actual_hash = sha256_file(target)
        if actual_hash.lower() != expected_hash.lower():
            problems.append(
                f"SHA256SUMS: {file_name} 哈希不匹配 "
                f"(actual={actual_hash}, expected={expected_hash.lower()})"
            )
    if not seen:
        problems.append("SHA256SUMS 未列出任何文件")
    return problems


def atomic_write_text(path: os.PathLike[str] | str, text: str) -> None:
    """以同目录临时文件 + os.replace 原子写出 UTF-8 文本，统一使用 LF 换行。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = target.parent / f".{target.name}.tmp-{os.getpid()}-{uuid.uuid4().hex}"
    try:
        with temp_path.open("x", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    except BaseException:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def render_csv(
    rows: Iterable[Mapping[str, object]],
    fieldnames: Sequence[str],
) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=list(fieldnames),
        lineterminator="\n",
        extrasaction="raise",
    )
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()
