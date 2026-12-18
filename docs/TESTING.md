# 测试与验收说明

## 1. 运行全部测试

从项目根目录运行（仅使用标准库 `unittest`）：

```text
python -m unittest discover -s tests -v
```

快速模式：

```text
python -B -m unittest discover -s tests -q
```

本次发布在 Python 3.12.4 上运行 43 个测试，全部通过。

## 2. 测试文件清单

| 文件 | 测试数 | 覆盖内容 |
|---|---:|---|
| `tests/test_core.py` | 10 | 阈值闭区间边界、五字段逐项低于阈值、八种掩码/intersection、good/middle/bad、非有限/空串/越界/布尔值拒绝、自定义阈值、聚合表不变量、缺失/重复/负计数/非法位拒绝、历史预期不匹配检测 |
| `tests/test_membership.py` | 7 | 合成 13 行样例全流程、成员列/判定/子集计数、聚合 JSON 无 ID、非有限输入拒绝且不产生/不覆盖输出、结构错误（缺列/重复 ID/空 ID/坏类别/空表/同路径/多列/重复表头）、历史类名别名与额外列、自定义阈值 |
| `tests/test_tables_and_validation.py` | 8 | 发布联合掩码表 24 行与历史预期、派生类别/判定表一致性、受控汇总 20 行/列安全/关键值/远端哈希、SHA256SUMS 与 `validate_release_data`、篡改掩码检测、受控汇总缺行检测、严格 CSV 解析错误 |
| `tests/test_cli.py` | 10 | `reconstruct` 表/JSON/CSV 输出、自定义表与 `--verify-defaults`、`validate`/`validate --json`、`membership` 合成样例、非有限输入失败、非法阈值失败、自定义阈值边界、`--help`/`--version`、未知子命令 |
| `tests/test_capture_script.py` | 3 | 服务端捕获脚本读三份合成评分表、只输出聚合、24 行掩码/子集/判定/类别、无 ID/路径、`--out-dir` 输出、`--expect-historical` 在合成输入上按哈希拒绝 |
| `tests/test_privacy.py` | 5 | 禁止扩展名、文本无历史样本 ID 形态、`data/` CSV 无逐样本列、`examples/` 仅 `SYN_` ID、`provenance.json` 隐私与 row-level 声明 |

## 3. 关键测试命令与预期

```text
python -m three_way_consensus validate
python -m three_way_consensus validate --json
python -m three_way_consensus reconstruct --format table
python -m three_way_consensus reconstruct --format csv
python -m three_way_consensus reconstruct --format json --out outputs/reconstruction.json
python -m three_way_consensus membership \
  --scores examples/synthetic_scores.csv \
  --out outputs/synthetic_membership.csv \
  --aggregate-out outputs/synthetic_aggregate.json
```

预期：

- `validate`：所有检查 `[PASS]`，`结果: PASS`，退出码 0；
- `reconstruct`：`Full=4977, R=3500, V=3474, C=3749, RV=3103, RC=3141, VC=3115,
  RVC=2880`，`good=2880, middle=1364, bad=733`，`历史预期校验: PASS`；
- 合成 `membership` 输入 13 行，得到 `RVC=2, RV=4, RC=4, VC=4, R=7, V=7, C=7,
  Full=13`，判定 `good=2, middle=9, bad=2`，退出码 0；
- 非有限示例
  `python -m three_way_consensus membership --scores examples/synthetic_scores_nonfinite.csv --out outputs/x.csv`
  必须以退出码 1 失败，stderr 含中文错误，且不生成 `outputs/x.csv`。

## 4. 数据验收核对表

| 项目 | 预期值 | 来源/验证 |
|---|---:|---|
| Full | 4977 | `validate` / `reconstruct` / 测试 |
| R | 3500 | 同上 |
| V | 3474 | 同上 |
| C | 3749 | 同上 |
| RV | 3103 | 同上 |
| RC | 3141 | 同上 |
| VC | 3115 | 同上 |
| RVC | 2880 | 同上 |
| bad | 733 | 同上 |
| middle | 1364 | 同上 |
| good | 2880 | 同上（= RVC） |
| Full 类别 normal/benign/malignant | 1578 / 2136 / 1263 | `subset_class_counts.csv` |
| RVC 类别 normal/benign/malignant | 1303 / 1114 / 463 | 同上 |
| 联合掩码行数 | 24 | `joint_pass_masks.csv` |
| 受控汇总行数 | 20 | `controlled_summary_by_condition.csv` |

## 5. 手动隐私验收

```text
python -m unittest tests.test_privacy -v
```

同时可人工检查：

- 无 `.pth/.pt/.ckpt/.docx/.jpg/.png` 等二进制/媒体/Word 文件；
- `data/` 下 CSV 仅有聚合列；
- `examples/` 中只有合成 ID；
- 文档来源只包含文件级服务器路径，不含逐图路径或患者/样本标识。

## 6. 测试环境说明

- 测试不联网、不调用远程服务器、不修改 `data/` 下发布文件（篡改检测在临时副本上进行）；
- 测试通过 `tests/_temp.py` 在系统临时目录下创建普通子目录并清理，避免依赖受限的
  `mkdtemp/mkstemp` 权限行为；
- 所有 CLI 测试通过 `python -m three_way_consensus` 以子进程方式调用，使用 UTF-8 输出；
- 标准库 `unittest` 可在 Linux/macOS/Windows 的 Python 3.10+ 上运行。
