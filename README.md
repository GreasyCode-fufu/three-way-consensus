# 三方共识

基于 ResNet34（R）、ViT-B/16（V）和冻结 DINOv2 线性探针（C）的折外可靠性筛选，
对胃黏膜共聚焦激光显微内镜（CLE）三分类训练集进行三方共识筛选研究。
历史训练集有 4,977 张图像；三方共同通过的 RVC 子集为 2,880 张，部分通过 1,364 张，
三方均未通过 733 张。

本发布包只包含**可公开的规则复现、聚合计数、受控验证安全汇总、历史纯规则摘录、
合成样例、标准库 CLI 与测试**。原始图像、患者/样本标识、逐图预测与路径、模型权重和
第三方训练代码保留在研究环境。

## 快速运行

在项目根目录使用 Python 3.10 或更新版本（已在 3.12.4 验证），仅需标准库，无需安装：

```text
python -B -m three_way_consensus validate
python -B -m three_way_consensus reconstruct
python -B -m three_way_consensus reconstruct --format csv
python -B -m unittest discover -s tests -q
```

历史预期数据校验值（默认 `reconstruct` 与 `validate` 均强制核对）：

```text
Full=4977, R=3500, V=3474, C=3749, RV=3103, RC=3141, VC=3115, RVC=2880
good=2880, middle=1364, bad=733
```

### 本地私有分数成员判定（单独命令）

研究者可在本地准备合并分数 CSV（`sample_id,class,r_pcr,r_q,v_pcr,v_q,c_pcr`），
用独立子命令生成逐样本成员资格；逐样本输出仅供本地使用，不进入本仓库：

```text
python -B -m three_way_consensus membership \
  --scores examples/synthetic_scores.csv \
  --out outputs/synthetic_membership.csv \
  --aggregate-out outputs/synthetic_aggregate.json
```

默认阈值：R/V 为 `pcr >= 0.60` 且 `q >= 0.60`，C 为 `pcr >= 0.50`；NaN/Inf、空值、
非数值和越界输入会被拒绝。`--aggregate-out` 与 stdout 摘要不含样本 ID。

## 文档索引

| 文档 | 内容 |
|---|---|
| [方案说明](docs/RESEARCH_PROTOCOL.md) | 研究问题、折外评价、阈值与下游对照 |
| [技术设计](docs/TECHNICAL_DESIGN.md) | 历史实现与公开复现的对应、两种使用方式 |
| [技术参考与包清单](docs/TECHNICAL_REFERENCE.md) | 模块清单、数据契约、公式、CLI 字段与错误处理 |
| [历史来源与溯源](docs/PROVENANCE.md) | 远程路径、SHA-256、行号、规则等价性与服务端只读聚合过程 |
| [来源摘要](docs/PROVENANCE_zh.md) | 数据与历史代码来源的简明说明 |
| [复现与使用](docs/REPRODUCIBILITY.md) | 环境、命令、输入输出契约、服务端捕获与哈希校验 |
| [范围与归档对比](docs/SCOPE.md) | 本发布与历史归档的覆盖估计、限制与不可恢复内容 |
| [隐私边界](docs/PRIVACY.md) | 禁止分发内容、合成数据、私有本地处理与自动审计 |
| [测试说明](docs/TESTING.md) | 43 个测试的清单、命令、预期与验收核对表 |
| [发布验收](docs/RELEASE_VALIDATION.md) | 数据重建结果与隐私/复现验收摘要 |
| [发布报告](REPORT.md) | 最终交付清单、实测结果与范围估计 |

## 项目目录

| 位置 | 内容 |
|---|---|
| `three_way_consensus/` | 标准库包：阈值、掩码聚合、子集重建、严格 CSV、校验、私有成员 CLI |
| `data/` | 联合掩码 24 行、子集类别 8 行、判定类别 4 行、受控汇总 20 行、`provenance.json`、`SHA256SUMS` |
| `historical/` | 原样纯规则摘录（`assign_grade`、子集规则段）与来源说明 |
| `scripts/` | 服务端只读三表聚合脚本（仅输出安全计数） |
| `examples/` | 仅含 `SYN_` 合成 ID 的分数样例与非有限值错误样例 |
| `tests/` | 标准库 `unittest` 测试（43 个） |
| `docs/` | 中文技术、溯源、复现、范围、隐私、测试与验收文档 |

## 数据文件

| 文件 | 行数（含表头） | 说明 |
|---|---:|---|
| `data/joint_pass_masks.csv` | 25 | `class × (r_pass,v_pass,c_pass) × count`，3 类 × 8 掩码 = 24 行 |
| `data/subset_class_counts.csv` | 9 | Full/R/V/C/RV/RC/VC/RVC 的 normal/benign/malignant/total |
| `data/verdict_by_class.csv` | 5 | normal/benign/malignant/total 的 good/middle/bad/total |
| `data/controlled_summary_by_condition.csv` | 21 | 20 行受控验证汇总（远程安全汇总表逐字节复制） |
| `data/provenance.json` | — | 来源路径、来源哈希、阈值、预期计数、安全声明 |
| `data/SHA256SUMS` | 6 | 上述 CSV/JSON 的 SHA-256 |

## 数据重建与校验

每类样本按 R/V/C 是否通过分为 8 种联合掩码；任意子集计数为满足对应选择器位均为 1
的掩码计数之和。例如 RVC 对应掩码 `111`（2,880），bad 对应 `000`（733），middle 为
其余六种掩码之和（1,364）。`validate` 核对：

1. `SHA256SUMS` 与所有数据文件字节哈希；
2. 24 行联合掩码表结构、历史预期子集/判定/类别计数；
3. `subset_class_counts.csv` 与 `verdict_by_class.csv` 同重建结果逐值一致；
4. 受控汇总 20 行、安全列集合、有限数值与 8 个关键条件值；
5. `provenance.json` 的来源哈希、阈值、预期计数与 `row_level_data_exported=false` 声明。

## 隐私声明

- 示例和测试仅使用合成 ID（`SYN_` / `CAP_` 前缀），不对应任何历史样本；
- `data/` 只有聚合计数，不存在 `sample_id`、`patient_id`、`image_path`、逐图概率等列；
- 无图像、权重/checkpoint、Word、凭证、第三方代码；
- 私有分数和逐样本输出仅由研究者本地生成，放在 `outputs/` 或 `private/`（已忽略）或仓库外；
- 来源文档中的远程路径均为脚本/聚合数据文件级路径，不含逐图路径。

更多细节见 `docs/PRIVACY.md`、`docs/PROVENANCE.md` 与 `docs/SCOPE.md`。
