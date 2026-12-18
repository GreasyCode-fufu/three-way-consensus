"""三方共识核心规则：阈值判定、联合掩码聚合与子集重建。

本模块只依赖 Python 标准库，不读取任何历史逐样本数据。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Mapping


SELECTORS = ("R", "V", "C")
SUBSETS = ("Full", "R", "V", "C", "RV", "RC", "VC", "RVC")
CLASSES = ("normal", "benign", "malignant")

# 历史目录名 / 类别名到本发布规范类别的映射。
CLASS_ALIASES = {
    "normal": "normal",
    "benign": "benign",
    "malignant": "malignant",
    "body_of_stomach_normal": "normal",
    "benign_lesions": "benign",
    "malignant_lesions": "malignant",
}

# 子集 -> 必须为 1 的选择器位（R, V, C）。
SUBSET_SELECTORS: dict[str, tuple[int, ...]] = {
    "Full": (),
    "R": (0,),
    "V": (1,),
    "C": (2,),
    "RV": (0, 1),
    "RC": (0, 2),
    "VC": (1, 2),
    "RVC": (0, 1, 2),
}

# 与 data/joint_pass_masks.csv 行序一致：R 为高位，C 为低位。
MASK_ORDER: tuple[tuple[int, int, int], ...] = tuple(
    (r, v, c) for r in (0, 1) for v in (0, 1) for c in (0, 1)
)

MASK_TABLE_FIELDS = ("class", "r_pass", "v_pass", "c_pass", "count")

# 历史归档核对值（2026-09-16 manifest 与 2026-12-18 只读重算一致）。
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

EXPECTED_VERDICT_COUNTS = {
    "good": 2880,
    "middle": 1364,
    "bad": 733,
}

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


class ConsensusError(ValueError):
    """本项目的输入、数据格式或校验错误基类。"""


class DataFormatError(ConsensusError):
    """聚合表、元数据或掩码结构不符合约定。"""


class ScoreError(ConsensusError):
    """研究者私有分数无效（非数值、非有限或超出取值范围）。"""


class ValidationError(ConsensusError):
    """数据校验失败，携带全部问题列表。"""

    def __init__(self, problems: Iterable[str]):
        self.problems = list(problems)
        message = "数据校验失败:\n" + "\n".join(f"  - {item}" for item in self.problems)
        super().__init__(message)


def normalize_class(value: object) -> str:
    """规范化类别名称，允许规范小写名与历史三类目录名。"""
    if not isinstance(value, str):
        raise DataFormatError(f"类别必须是字符串，收到: {value!r}")
    text = value.strip()
    if not text:
        raise DataFormatError("类别不能为空")
    key = text.lower()
    if key in CLASS_ALIASES:
        return CLASS_ALIASES[key]
    raise DataFormatError(
        f"未知类别 {value!r}；允许 normal / benign / malignant "
        "(或历史目录名 body_of_stomach_normal / Benign_lesions / Malignant_lesions)"
    )


def parse_bit(value: object, field_name: str) -> int:
    """把掩码位解析为严格整数 0 或 1。"""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        if value in (0, 1):
            return value
    elif isinstance(value, str):
        text = value.strip()
        if text in ("0", "1"):
            return int(text)
    raise DataFormatError(f"{field_name} 必须是 0 或 1，收到: {value!r}")


def parse_count(value: object, field_name: str = "count") -> int:
    """解析非负整数计数；拒绝负数、布尔值、小数和空值。"""
    if isinstance(value, bool):
        raise DataFormatError(f"{field_name} 必须是非负整数，收到布尔值")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise DataFormatError(f"{field_name} 不能为空")
        try:
            result = int(text, 10)
        except ValueError as exc:
            raise DataFormatError(f"{field_name} 必须是非负整数，收到: {value!r}") from exc
    else:
        raise DataFormatError(f"{field_name} 必须是非负整数，收到: {value!r}")
    if result < 0:
        raise DataFormatError(f"{field_name} 不能为负数: {result}")
    return result


def parse_score(value: object, field_name: str) -> float:
    """解析 [0, 1] 内的有限分数；拒绝 NaN、±Inf、空串和越界值。"""
    if isinstance(value, bool):
        raise ScoreError(f"{field_name} 必须是有限数值，收到布尔值")
    if value is None:
        raise ScoreError(f"{field_name} 不能为空")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ScoreError(f"{field_name} 不能为空")
        raw: object = text
    else:
        raw = value
    try:
        number = float(raw)
    except (TypeError, ValueError) as exc:
        raise ScoreError(f"{field_name} 必须是数值，收到: {value!r}") from exc
    if not math.isfinite(number):
        raise ScoreError(f"{field_name} 必须是有限数值，收到: {value!r}")
    if number < 0.0 or number > 1.0:
        raise ScoreError(f"{field_name} 必须在 [0, 1] 内，收到: {number!r}")
    return number


def _validate_threshold(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataFormatError(f"阈值 {name} 必须是数值，收到: {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise DataFormatError(f"阈值 {name} 必须是有限数值，收到: {value!r}")
    if number < 0.0 or number > 1.0:
        raise DataFormatError(f"阈值 {name} 必须在 [0, 1] 内，收到: {value!r}")
    return number


@dataclass(frozen=True)
class Thresholds:
    """R/V/C 三选择器的通过阈值（闭区间 >=）。"""

    r_pcr_min: float = 0.60
    r_q_min: float = 0.60
    v_pcr_min: float = 0.60
    v_q_min: float = 0.60
    c_pcr_min: float = 0.50

    def __post_init__(self) -> None:
        for name in ("r_pcr_min", "r_q_min", "v_pcr_min", "v_q_min", "c_pcr_min"):
            _validate_threshold(name, getattr(self, name))

    def to_dict(self) -> dict[str, float]:
        return {
            "r_pcr_min": float(self.r_pcr_min),
            "r_q_min": float(self.r_q_min),
            "v_pcr_min": float(self.v_pcr_min),
            "v_q_min": float(self.v_q_min),
            "c_pcr_min": float(self.c_pcr_min),
        }


DEFAULT_THRESHOLDS = Thresholds()


@dataclass(frozen=True)
class SampleDecision:
    """单个样本的选择器通过与三方判定结果。"""

    r_pass: bool
    v_pass: bool
    c_pass: bool
    pass_count: int
    verdict: str

    @property
    def mask(self) -> tuple[int, int, int]:
        return (int(self.r_pass), int(self.v_pass), int(self.c_pass))

    def in_subset(self, subset: str) -> bool:
        if subset not in SUBSET_SELECTORS:
            raise KeyError(f"未知子集: {subset!r}")
        bits = self.mask
        return all(bits[index] == 1 for index in SUBSET_SELECTORS[subset])

    def memberships(self) -> dict[str, bool]:
        return {subset: self.in_subset(subset) for subset in SUBSETS}


def evaluate_scores(
    r_pcr: object,
    r_q: object,
    v_pcr: object,
    v_q: object,
    c_pcr: object,
    thresholds: Thresholds | None = None,
) -> SampleDecision:
    """按历史三方共识阈值判定单个样本。

    R 通过: r_pcr >= r_pcr_min 且 r_q >= r_q_min
    V 通过: v_pcr >= v_pcr_min 且 v_q >= v_q_min
    C 通过: c_pcr >= c_pcr_min
    三方判定: 全通过=good (=RVC)，全不通过=bad，其余=middle。
    """
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS
    if not isinstance(thresholds, Thresholds):
        raise TypeError("thresholds 必须是 Thresholds 实例")

    r_pcr_value = parse_score(r_pcr, "r_pcr")
    r_q_value = parse_score(r_q, "r_q")
    v_pcr_value = parse_score(v_pcr, "v_pcr")
    v_q_value = parse_score(v_q, "v_q")
    c_pcr_value = parse_score(c_pcr, "c_pcr")

    r_pass = r_pcr_value >= thresholds.r_pcr_min and r_q_value >= thresholds.r_q_min
    v_pass = v_pcr_value >= thresholds.v_pcr_min and v_q_value >= thresholds.v_q_min
    c_pass = c_pcr_value >= thresholds.c_pcr_min
    pass_count = int(r_pass) + int(v_pass) + int(c_pass)
    if pass_count == 3:
        verdict = "good"
    elif pass_count == 0:
        verdict = "bad"
    else:
        verdict = "middle"
    return SampleDecision(
        r_pass=r_pass,
        v_pass=v_pass,
        c_pass=c_pass,
        pass_count=pass_count,
        verdict=verdict,
    )


@dataclass
class Reconstruction:
    """由 3 类 × 8 联合掩码计数重建出的全部聚合结果。"""

    mask_counts: dict[str, dict[tuple[int, int, int], int]]
    total: int
    class_totals: dict[str, int]
    subset_counts: dict[str, int]
    subset_class_counts: dict[str, dict[str, int]]
    verdict_counts: dict[str, int]
    verdict_by_class: dict[str, dict[str, int]]

    def mask_rows(self) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for class_name in CLASSES:
            for mask in MASK_ORDER:
                rows.append(
                    {
                        "class": class_name,
                        "r_pass": mask[0],
                        "v_pass": mask[1],
                        "c_pass": mask[2],
                        "count": self.mask_counts[class_name][mask],
                    }
                )
        return rows

    def to_dict(self) -> dict[str, object]:
        return {
            "total": self.total,
            "class_totals": {name: self.class_totals[name] for name in CLASSES},
            "subset_counts": {name: self.subset_counts[name] for name in SUBSETS},
            "subset_class_counts": {
                name: {cls: self.subset_class_counts[name][cls] for cls in CLASSES}
                for name in SUBSETS
            },
            "verdict_counts": {
                key: self.verdict_counts[key] for key in ("good", "middle", "bad")
            },
            "verdict_by_class": {
                cls: {key: self.verdict_by_class[cls][key] for key in ("good", "middle", "bad")}
                for cls in CLASSES
            },
            "mask_counts": self.mask_rows(),
        }


def _mask_in_subset(mask: tuple[int, int, int], subset: str) -> bool:
    return all(mask[index] == 1 for index in SUBSET_SELECTORS[subset])


def reconstruct_from_mask_counts(
    class_mask_counts: Mapping[str, Mapping[tuple[int, int, int], int]],
) -> Reconstruction:
    """从“类别 -> 联合掩码 -> 计数”重建子集计数、类别计数与三方判定。"""
    if not isinstance(class_mask_counts, Mapping):
        raise DataFormatError("class_mask_counts 必须是映射")

    normalized: dict[str, dict[tuple[int, int, int], int]] = {}
    for raw_class, raw_masks in class_mask_counts.items():
        class_name = normalize_class(raw_class)
        if class_name in normalized:
            raise DataFormatError(f"类别重复: {class_name}")
        if not isinstance(raw_masks, Mapping):
            raise DataFormatError(f"类别 {class_name} 的掩码计数必须是映射")
        parsed_masks: dict[tuple[int, int, int], int] = {}
        for raw_mask, raw_count in raw_masks.items():
            if not isinstance(raw_mask, tuple) or len(raw_mask) != 3:
                raise DataFormatError(
                    f"类别 {class_name} 的掩码必须是 (r_pass, v_pass, c_pass)，收到: {raw_mask!r}"
                )
            mask = (
                parse_bit(raw_mask[0], "r_pass"),
                parse_bit(raw_mask[1], "v_pass"),
                parse_bit(raw_mask[2], "c_pass"),
            )
            if mask in parsed_masks:
                raise DataFormatError(f"类别 {class_name} 存在重复掩码: {mask}")
            parsed_masks[mask] = parse_count(raw_count, "count")
        missing_masks = [mask for mask in MASK_ORDER if mask not in parsed_masks]
        extra_masks = [mask for mask in parsed_masks if mask not in MASK_ORDER]
        if missing_masks or extra_masks:
            raise DataFormatError(
                f"类别 {class_name} 掩码不完整: missing={missing_masks}, extra={extra_masks}"
            )
        normalized[class_name] = {
            mask: parsed_masks[mask] for mask in MASK_ORDER
        }

    missing_classes = [cls for cls in CLASSES if cls not in normalized]
    extra_classes = [cls for cls in normalized if cls not in CLASSES]
    if missing_classes or extra_classes:
        raise DataFormatError(
            f"类别集合不完整: missing={missing_classes}, extra={extra_classes}"
        )

    class_totals = {
        cls: sum(normalized[cls][mask] for mask in MASK_ORDER) for cls in CLASSES
    }
    total = sum(class_totals.values())

    subset_counts = {subset: 0 for subset in SUBSETS}
    subset_class_counts = {
        subset: {cls: 0 for cls in CLASSES} for subset in SUBSETS
    }
    for cls in CLASSES:
        for mask in MASK_ORDER:
            count = normalized[cls][mask]
            for subset in SUBSETS:
                if _mask_in_subset(mask, subset):
                    subset_counts[subset] += count
                    subset_class_counts[subset][cls] += count

    verdict_by_class: dict[str, dict[str, int]] = {}
    for cls in CLASSES:
        good = normalized[cls][(1, 1, 1)]
        bad = normalized[cls][(0, 0, 0)]
        middle = sum(
            normalized[cls][mask]
            for mask in MASK_ORDER
            if 0 < sum(mask) < 3
        )
        if good + middle + bad != class_totals[cls]:
            raise DataFormatError(f"类别 {cls} 的三方判定合计与类别总数不一致")
        verdict_by_class[cls] = {"good": good, "middle": middle, "bad": bad}

    verdict_counts = {
        key: sum(verdict_by_class[cls][key] for cls in CLASSES)
        for key in ("good", "middle", "bad")
    }

    # 结构不变量，正常路径不会触发；触发即说明上游聚合逻辑错误。
    if subset_counts["Full"] != total:
        raise DataFormatError("Full 子集计数与总样本数不一致")
    if subset_counts["RVC"] != verdict_counts["good"]:
        raise DataFormatError("RVC 计数与 good 判定不一致")
    if sum(verdict_counts.values()) != total:
        raise DataFormatError("good + middle + bad 与总样本数不一致")
    for subset in SUBSETS:
        if sum(subset_class_counts[subset].values()) != subset_counts[subset]:
            raise DataFormatError(f"子集 {subset} 的类别计数之和与子集计数不一致")

    return Reconstruction(
        mask_counts=normalized,
        total=total,
        class_totals=class_totals,
        subset_counts=subset_counts,
        subset_class_counts=subset_class_counts,
        verdict_counts=verdict_counts,
        verdict_by_class=verdict_by_class,
    )


def reconstruct_from_mask_rows(rows: Iterable[Mapping[str, object]]) -> Reconstruction:
    """从 24 行掩码记录表（class, r_pass, v_pass, c_pass, count）重建。"""
    counts_by_class: dict[str, dict[tuple[int, int, int], int]] = {}
    row_count = 0
    for row_number, row in enumerate(rows, start=1):
        if not isinstance(row, Mapping):
            raise DataFormatError(f"第 {row_number} 行不是映射")
        keys = set(row.keys())
        required = set(MASK_TABLE_FIELDS)
        if keys != required:
            raise DataFormatError(
                f"第 {row_number} 行字段不符；需要 {list(MASK_TABLE_FIELDS)}，"
                f"实际 {sorted(keys)}"
            )
        class_name = normalize_class(row["class"])
        mask = (
            parse_bit(row["r_pass"], "r_pass"),
            parse_bit(row["v_pass"], "v_pass"),
            parse_bit(row["c_pass"], "c_pass"),
        )
        count = parse_count(row["count"], "count")
        class_counts = counts_by_class.setdefault(class_name, {})
        if mask in class_counts:
            raise DataFormatError(
                f"第 {row_number} 行重复: class={class_name}, "
                f"mask=({mask[0]},{mask[1]},{mask[2]})"
            )
        class_counts[mask] = count
        row_count += 1
    expected_rows = len(CLASSES) * len(MASK_ORDER)
    if row_count != expected_rows:
        # 缺失/重复类别或掩码会先被 reconstruct_from_mask_counts 拒绝；
        # 这里保留行数检查以捕获异常结构。
        reconstruct_from_mask_counts(counts_by_class)
        raise DataFormatError(
            f"联合掩码表应有 {expected_rows} 行，实际 {row_count} 行"
        )
    return reconstruct_from_mask_counts(counts_by_class)


def compare_expected_counts(reconstruction: Reconstruction) -> list[str]:
    """与历史归档预期核对；返回不匹配项列表（空列表表示全部通过）。"""
    problems: list[str] = []
    for name, expected in EXPECTED_SUBSET_COUNTS.items():
        actual = reconstruction.subset_counts.get(name)
        if actual != expected:
            problems.append(f"子集 {name}: actual={actual}, expected={expected}")
    for name, expected in EXPECTED_VERDICT_COUNTS.items():
        actual = reconstruction.verdict_counts.get(name)
        if actual != expected:
            problems.append(f"判定 {name}: actual={actual}, expected={expected}")
    for subset, class_map in EXPECTED_CLASS_COUNTS.items():
        actual_map = reconstruction.subset_class_counts.get(subset, {})
        for class_name, expected in class_map.items():
            actual = actual_map.get(class_name)
            if actual != expected:
                problems.append(
                    f"子集 {subset} 类别 {class_name}: actual={actual}, expected={expected}"
                )
    return problems
