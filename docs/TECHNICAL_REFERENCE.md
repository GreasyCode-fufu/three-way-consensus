# 技术参考与包清单

## 1. 模块清单

| 文件 | 职责 |
|---|---|
| `three_way_consensus/__init__.py` | 版本与核心导出 |
| `three_way_consensus/__main__.py` | `python -m three_way_consensus` 入口 |
| `three_way_consensus/core.py` | 阈值、分数校验、`SampleDecision`、联合掩码聚合、`Reconstruction`、历史预期核对 |
| `three_way_consensus/tables.py` | 严格 CSV 解析、路径常量、SHA-256、原子写文本、CSV 渲染 |
| `three_way_consensus/membership.py` | 私有分数 CSV 的本地逐样本成员判定与安全聚合输出 |
| `three_way_consensus/validation.py` | 发布数据包一致性、受控汇总值、provenance 校验 |
| `three_way_consensus/cli.py` | `reconstruct` / `validate` / `membership` 子命令 |
| `scripts/capture_aggregates_server_side.py` | 在服务端只读连接三份 grading CSV 并输出安全聚合（独立标准库脚本） |
| `historical/` | 原样纯规则摘录与来源说明 |
| `data/` | 公开聚合表、受控汇总、provenance 与 SHA256SUMS |
| `examples/` | 合成输入样例 |
| `tests/` | 标准库 unittest 测试套件 |
| `docs/` | 中文协议、技术、溯源、复现、范围、隐私、测试与验收文档 |

## 2. 数据契约

### 2.1 `data/joint_pass_masks.csv`

字段固定为 `class,r_pass,v_pass,c_pass,count`，共 24 行 = 3 类 × 8 种位组合：

- `class ∈ {normal, benign, malignant}`；
- `r_pass/v_pass/c_pass ∈ {0,1}`；
- `count` 为非负整数；
- 每类必须恰好 8 行且每个掩码组合唯一；总计必须为 4,977。

聚合表只保存计数，不含任何 `sample_id` 或其他逐样本字段。

### 2.2 重建公式

对类别 `k` 与掩码 `m=(r,v,c)`，令 `n[k,m]` 为计数。对子集 `S` 定义其选择器集合
`I(S)`：`Full=∅`、`R={R}`、`V={V}`、`C={C}`、`RV={R,V}`、`RC={R,C}`、`VC={V,C}`、
`RVC={R,V,C}`，则

```text
subset_count[S] = Σ_k Σ_m n[k,m] · [∀i∈I(S): m_i = 1]
class_count[S,k] = Σ_m n[k,m] · [∀i∈I(S): m_i = 1]
```

三方判定：

```text
good = subset_count[RVC] = Σ_k n[k,(1,1,1)]
bad  = Σ_k n[k,(0,0,0)]
middle = Σ_k Σ_{m: 1 <= popcount(m) <= 2} n[k,m]
按类别的 good/middle/bad 同理按类别分别求和。
```

结构不变量（代码内断言/校验）：`Full = total`、`sum(subset_class_counts[S]) =
subset_count[S]`、`RVC = good`、`good + middle + bad = total`。

### 2.3 `data/subset_class_counts.csv`

字段 `subset,normal,benign,malignant,total`，8 行（Full/R/V/C/RV/RC/VC/RVC）。
每行 `normal+benign+malignant=total`，与联合掩码重建逐值一致。

### 2.4 `data/verdict_by_class.csv`

字段 `class,good,middle,bad,total`，4 行（normal/benign/malignant/total）。
每行 `good+middle+bad=total`，total 行为三类之和。

### 2.5 `data/controlled_summary_by_condition.csv`

字段精确等于历史安全汇总列（22 列，见 `tables.CONTROLLED_SUMMARY_FIELDS`），共 20 行；
不允许 `sample_id`、`patient_id`、`image_path` 等逐样本列。`validate` 检查所有
mean/std 为有限数值，并核对 8 个关键条件行的 `accuracy_mean`/`macro_f1_mean`。

### 2.6 `data/provenance.json`

包含 `schema_version=1`、`captured_at`、远程根路径、阈值、`expected`（子集/判定/类别
计数）、`sources`（三份 grading CSV、受控汇总、权威 RVC 交叉核对、历史代码路径与哈希）、
`server_side_aggregation`（只读三表 join、行数、等价性、`row_level_data_exported=false`）
与 `privacy` 声明。

## 3. 规则实现细节

默认阈值（`Thresholds`）：

| 字段 | 默认值 | 含义 |
|---|---:|---|
| `r_pcr_min` | 0.60 | R 预测正确比例下限 |
| `r_q_min` | 0.60 | R 真实类别平均概率下限 |
| `v_pcr_min` | 0.60 | V 预测正确比例下限 |
| `v_q_min` | 0.60 | V 真实类别平均概率下限 |
| `c_pcr_min` | 0.50 | C 预测正确比例下限 |

所有阈值与分数必须是 `[0,1]` 内有限数；比较为闭区间 `>=`。`parse_score` 拒绝：
NaN、±Inf、空串、非数值、布尔值、`<0`、`>1`。`parse_count` 拒绝负数、布尔值、
小数与空值。`Thresholds.__post_init__` 同样拒绝无效阈值（包括非有限值）。

`SampleDecision` 字段：`r_pass`、`v_pass`、`c_pass`、`pass_count`、`verdict`；
属性 `mask=(r,v,c)`；方法 `in_subset(subset)` 与 `memberships()`。
`verdict`：`pass_count==3 → good`，`0 → bad`，其余 `middle`。

## 4. 命令行接口

### 4.1 `reconstruct`

```text
python -m three_way_consensus reconstruct
  [--table PATH] [--format table|json|csv] [--out PATH] [--verify-defaults]
```

默认表为 `data/joint_pass_masks.csv`。使用默认表时自动核对历史预期；自定义表需显式
`--verify-defaults`。输出 `table`（中文可读表）、`json`（含 `mask_counts` 24 行）或
`csv`（subset × class）。`--out` 原子写出文件；省略则打印标准输出。

### 4.2 `validate`

```text
python -m three_way_consensus validate [--data-dir PATH] [--json]
```

默认校验 `data/`；`--json` 输出 `ok/problems/checks/reconstruction`。任何问题均返回
退出码 1，并在 stderr 列出全部问题或 JSON 中返回 `problems`。

### 4.3 `membership`

```text
python -m three_way_consensus membership \
  --scores PRIVATE.csv --out MEMBERS.csv \
  [--aggregate-out AGG.json] \
  [--r-pcr-min ... --r-q-min ... --v-pcr-min ... --v-q-min ... --c-pcr-min ...]
```

输入额外列会被忽略；输出列固定为
`sample_id,class,r_pass,v_pass,c_pass,pass_count,verdict,R,V,C,RV,RC,VC,RVC`。
输出 CSV 逐行流式写入同目录临时文件，全部校验与聚合完成后才替换目标文件。
纯聚合摘要（stdout/`--aggregate-out`）不含样本 ID。

## 5. 安全与输入校验顺序

1. 命令行参数/阈值校验（`Thresholds`）；
2. 输入路径存在且不等于输出路径；
3. 严格表头与丢列/多列检测；
4. 逐行 ID 唯一性、类别、分数有限性与值域校验；
5. 聚合重建与结构不变量检查；
6. 原子替换输出文件。

任一步失败均抛出带行号/列名的中文错误，命令退出码 1，且不产生最终输出文件。

## 6. 测试与文档

- 测试命令：`python -m unittest discover -s tests -v`（仅标准库）；
- 测试覆盖：阈值边界、8 种掩码/交集、bad/middle、非有限与越界输入、重复 ID/缺列、
  原子写失败不覆盖、受控汇总值、哈希与篡改检测、隐私扫描、合成服务端捕获脚本；
- 文档清单：`README.md`、`docs/RESEARCH_PROTOCOL.md`、`docs/TECHNICAL_DESIGN.md`、
  `docs/PROVENANCE.md`、`docs/PROVENANCE_zh.md`、`docs/REPRODUCIBILITY.md`、
  `docs/SCOPE.md`、`docs/PRIVACY.md`、`docs/TESTING.md`、
  `docs/RELEASE_VALIDATION.md`、`REPORT.md`。
