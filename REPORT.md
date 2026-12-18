# 三方共识发布报告

日期：2026-12-18（UTC 捕获时间 `2026-12-18T10:08:42Z`）

## 1. 交付目标与结论

本目录已完成一个独立的、仅依赖 Python 标准库的“三方共识”研究代码与安全聚合数据发布：

- 从公开的 `class × (r_pass,v_pass,c_pass)` 联合掩码计数表重建
  `R/V/C/RV/RC/VC/RVC`、`Full`、`good/middle/bad` 与类别计数；
- 提供独立 `membership` 命令，供研究者用本地私有分数生成逐样本成员资格与安全聚合摘要；
- 仅从远程 `ubuntu-server` 只读捕获安全聚合结果：受控验证汇总 20 行、24 行联合掩码计数、
  8 行子集类别计数、4 行判定类别计数；
- 完成中文方案、技术、溯源、复现、范围、隐私、测试与验收文档；
- 完成 43 个标准库测试并全部通过。

所有历史预期计数均核对一致：

| 项目 | 预期 | 实测/重建 |
|---|---:|---:|
| Full | 4977 | 4977 |
| R | 3500 | 3500 |
| V | 3474 | 3474 |
| C | 3749 | 3749 |
| RV | 3103 | 3103 |
| RC | 3141 | 3141 |
| VC | 3115 | 3115 |
| RVC | 2880 | 2880 |
| good | 2880 | 2880 |
| middle | 1364 | 1364 |
| bad | 733 | 733 |

## 2. 包清单与规模

可发布文件共 41 个（含本报告；不含 `__pycache__` 与沙箱遗留空目录），其中 Python 文件
18 个 / 3,588 行，文档 10+ 个 / 中文正文约 900 行，数据 6 个 / 257 行。

| 位置 | 文件数 | 行数 | 说明 |
|---|---:|---:|---|
| `three_way_consensus/` | 7 | 1,715 | `__init__`, `__main__`, `core`, `tables`, `membership`, `validation`, `cli` |
| `tests/` | 8 | 1,389 | 6 个测试模块 + `_temp.py` + `__init__.py`，共 43 个测试 |
| `scripts/` | 1 | 426 | `capture_aggregates_server_side.py`（独立标准库服务端聚合） |
| `data/` | 6 | 257 | 4 个聚合 CSV + `provenance.json` + `SHA256SUMS` |
| `historical/` | 3 | 76 | 2 个原样纯规则摘录 + 来源说明 |
| `examples/` | 2 | 18 | 合成边界样例 + 非有限值错误样例（均为 `SYN_` ID） |
| `docs/` | 10 | 729 | 方案、技术、技术参考、溯源、复现、范围、隐私、测试、验收等 |
| 根目录 | 4 | — | `README.md`, `REPORT.md`, `.gitignore`, `.gitattributes` |

核心入口：

- `python -m three_way_consensus reconstruct [--format table|json|csv]`
- `python -m three_way_consensus validate [--json]`
- `python -m three_way_consensus membership --scores ... --out ... [--aggregate-out ...]`
- `python -m unittest discover -s tests -v`

## 3. 数据捕获与校验

### 3.1 服务端只读聚合

2026-12-18 通过 `ubuntu-server` 只读读取三份 grading CSV，按 `sample_id` 对齐后只输出
聚合计数，未输出任何逐样本 ID、路径或概率：

- R 输入：`/home/login/data/cle/sunfuxiang/classifyML/outputs_3class_resnet_newnormal/train_sample_grading.csv`
  （SHA-256 `50f179e99e183f54bccdb910d0b3d141b2ee7237fb7a09ff017e42f358485deb`）
- V 输入：`/home/login/data/cle/sunfuxiang/classifyML/outputs_3class_vit_newnormal/train_sample_grading.csv`
  （SHA-256 `ab6b3e8537599ed391ce5801d174c9c726ff79d6224466adf473f31c5fd18271`）
- C 输入：`/home/login/data/cle/sunfuxiang/CUFIT0613/cufit_lpm_oof_3class_newnormal.csv`
  （SHA-256 `fd334915e9c296896c796e2874503fb891ed445b2aa9f202c4b367613ebcadd8`）

三份输入均 4,977 行、4,977 个唯一 `sample_id`、样本集合完全一致、类别一致；
R/V 中 `grade ∈ {A,B,C}` 与 `pcr >= 0.60 且 q >= 0.60` 的不一致行数为 0；
24 个掩码合计 4,977。权威 RVC 文件
`CUFIT0613/consensus3_oof_good_sample_ids.csv`（SHA-256
`3a560fa55ab65ca08ddf742b492393515ba7cc077b710bb232ede5cc3e27dbc8`）仅用于历史
交叉核对记录（2,880），未参与三表 join、未复制。

### 3.2 本地数据文件哈希

`data/SHA256SUMS` 当前内容对应：

| 文件 | SHA-256 |
|---|---|
| `controlled_summary_by_condition.csv` | `6a44492f6668515873d32f7f5dbb50f867f446157533888266acfcf8c03e32bc` |
| `joint_pass_masks.csv` | `19bf5ecf2c4f49098e75ffcaca6a654d2fb3e640d70549f5445a9a31c430ebc1` |
| `provenance.json` | `b7ade3b939e3e307c03d68acadddb55cdf95abc06f4ed51e74eea0fbed096a83` |
| `subset_class_counts.csv` | `9f3e6dbf51384645485cbce8adbea4546c39a99da5b82506c0a6fde385ca52fe` |
| `verdict_by_class.csv` | `0dd1d7acd2ed50706455c686aba9b36e5fe4a664dc526692d9702bccfbe2693b` |

`controlled_summary_by_condition.csv` 与远端
`/home/login/data/cle/sunfuxiang/controlled_validation_batch/SUMMARY_BY_CONDITION.csv`
逐字节一致（远端原始 SHA-256 `6a44492f...`），共 20 行安全汇总，无逐样本列。
受控关键条件行（Unified Full/RC/RVC、RandomFull2880、RandomRC2880、legacy Full/RVC、
September RC reference）的 `accuracy_mean` 与 `macro_f1_mean` 已在 `validate` 中核对。

### 3.3 历史代码溯源

记录并核对哈希的源文件：

- `classifyML/KFold.py` SHA-256 `6a9c018b...`（`assign_grade` 第 1058–1084 行；
  A/B/C 等价于 `pcr>=0.60 且 q>=0.60`）；
- `CUFIT0613/train_cufit_kfold.py` SHA-256 `4f23cf4e...`（三轮 OOF 均值聚合第 224–243
  行；依赖 PyTorch 等，不摘录代码）；
- `classifyML/scripts/build_consensus_ablation_manifests.py` SHA-256 `d692ef65...`
  （第 164–175 行 `good_r/good_v/good_c` 与交集规则）。

纯规则原样摘录位于 `historical/`。完整路径、行号、哈希与捕获过程见
`docs/PROVENANCE.md` 与 `data/provenance.json`。

## 4. 验证结果

### 4.1 自动化测试

```text
python -m unittest discover -s tests -v
```

结果：`Ran 43 tests in 1.440s`，`OK`。

覆盖范围：

- 阈值闭区间边界（R/V 0.60/0.60，C 0.50）、逐项略低失败、8 种掩码与交集；
- good/middle/bad 定义、类别计数、联合掩码结构不变量；
- NaN/±Inf/空串/非数值/越界/布尔分数拒绝；无效阈值拒绝；
- 重复 `sample_id`、缺列、多列、重复表头、空表、同路径输出拒绝；
- 非有限输入失败时不生成、不覆盖输出；
- 合成样例 13 行成员判定与聚合摘要；
- 受控汇总 20 行、关键值、远端哈希、篡改与缺行检测；
- 服务端捕获脚本只输出聚合、无 ID/路径；
- 隐私扫描（禁止扩展名、无历史样本 ID 形态、数据无逐样本列、示例仅 `SYN_`）。

### 4.2 命令行验收

```text
python -B -m three_way_consensus validate
```

8 项 `[PASS]`，输出 `Full=4977, R=3500, V=3474, C=3749, RV=3103, RC=3141, VC=3115,
RVC=2880`、`good=2880, middle=1364, bad=733`，`结果: PASS`，退出码 0。

```text
python -B -m three_way_consensus reconstruct --format csv
```

输出与 `data/subset_class_counts.csv` 一致的 8 行，退出码 0。

合成私有分数命令：

```text
python -B -m three_way_consensus membership \
  --scores examples/synthetic_scores.csv \
  --out outputs/synthetic_membership.csv \
  --aggregate-out outputs/synthetic_aggregate.json
```

13 行输入得到 `RVC=2, RV=4, RC=4, VC=4, R=7, V=7, C=7, Full=13`，
`good=2, middle=9, bad=2`；stdout 与聚合 JSON 不含样本 ID，退出码 0。
非有限示例 `examples/synthetic_scores_nonfinite.csv` 以退出码 1 失败且不产生输出文件。

## 5. 范围估计（本发布 vs 历史归档）

| 维度 | 覆盖 | 说明 |
|---|---|---|
| 三方阈值与交集规则 | 100% | R/V pcr/q 0.60 与 C pcr 0.50，含 grade 等价性说明 |
| 聚合重建逻辑 | 100% | 24 行掩码 → 8 子集、good/middle/bad、类别计数 |
| 公开聚合数据 | 100% | 24/24 掩码、8/8 子集类别、4/4 判定、20/20 受控汇总 |
| 历史预期校验 | 全部通过 | 8 子集 + 3 判定 + 24 类别单元格 |
| 历史源码 | 2 段纯规则摘录 | 其余记录路径/哈希/行号 |
| 逐样本原始表/患者/图像/权重 | 0% | 按隐私边界不复制 |
| 训练/评估重跑 | 0% | 无第三方框架、权重或图像 |

按文件体积/代码量估计，本发布不足历史归档的 5%；历史归档主体是 4,977 张图像、
逐样本 OOF 评分/预测表、模型权重和依赖 PyTorch 的训练/评估代码。本发布覆盖了
所有**可公开的聚合规则与汇总证据**，但不具备逐样本恢复或训练复现能力。该边界是有意的
隐私与可复现性设计；详见 `docs/SCOPE.md`。

## 6. 隐私与发布边界审计

- 无图像、权重/checkpoint、Word、凭证、第三方代码；
- `data/` 下 CSV 表头无 `sample_id`、`patient_id`、`image_path`、`probability` 等逐样本列；
- 所有示例与测试 ID 均为 `SYN_` / `CAP_` 合成前缀；
- 文档和 provenance 只含文件级服务器路径与聚合值，不含逐图路径或真实样本 ID；
- `docs/PRIVACY.md` 与 `tests/test_privacy.py` 记录并自动检查上述边界。

## 7. 已知环境说明与限制

- 测试辅助使用系统临时目录下的普通子目录（`tests/_temp.py`），以避免受限沙箱对
  `mkdtemp/mkstemp` 的权限问题；生产代码的原子写已改为同目录唯一临时文件 + 原子替换。
- 本发布未重跑训练/评估；受控验证数值是远程汇总表的逐字节捕获，不是本地重新训练结果。
- 受控验证结果仍受历史固定测试集、单中心、三种子等限制，详见
  `docs/RESEARCH_PROTOCOL.md`、`docs/SCOPE.md` 与历史受控报告摘要。

## 8. 复现入口

```text
python -B -m three_way_consensus validate
python -B -m three_way_consensus reconstruct
python -B -m unittest discover -s tests -v
python -B -m three_way_consensus membership --scores examples/synthetic_scores.csv --out outputs/synthetic_membership.csv
```

更多细节：`README.md`、`docs/PROVENANCE.md`、`docs/REPRODUCIBILITY.md`、
`docs/TECHNICAL_REFERENCE.md`、`docs/SCOPE.md`、`docs/PRIVACY.md`、`docs/TESTING.md`。
