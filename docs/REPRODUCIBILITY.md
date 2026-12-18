# 复现与使用说明

## 1. 环境要求

- Python 3.10 或更新版本（本发布在 Python 3.12.4 上验证；远程服务端为 Python 3.12.3）。
- 仅使用 Python 标准库；不需要安装 numpy、pandas、PyTorch 或任何第三方包。
- 无需 Git、无需联网、无需 GPU。在项目根目录直接运行即可。

## 2. 快速自检

从项目根目录运行：

```text
python -m three_way_consensus validate
python -m three_way_consensus reconstruct
python -m unittest discover -s tests -v
```

预期结果：

- `validate` 输出全部 `[PASS]`，并以 `结果: PASS` 结束；
- `reconstruct` 输出子集计数 `Full=4977, R=3500, V=3474, C=3749, RV=3103,
  RC=3141, VC=3115, RVC=2880`，判定 `good=2880, middle=1364, bad=733`，
  并显示 `历史预期校验: PASS`；
- 测试全部通过（具体数量和命令见 `docs/TESTING.md`）。

机器可读校验结果：

```text
python -m three_way_consensus validate --json
```

## 3. 从聚合表重建子集

默认读取发布包 `data/joint_pass_masks.csv`（24 行：3 类 × 8 种 R/V/C 通过掩码）：

```text
python -m three_way_consensus reconstruct --format table
python -m three_way_consensus reconstruct --format json --out outputs/reconstruction.json
python -m three_way_consensus reconstruct --format csv
```

`--format csv` 输出 `subset,normal,benign,malignant,total` 8 行。使用自定义聚合表时：

```text
python -m three_way_consensus reconstruct --table path/to/masks.csv --format json
```

使用自定义表时默认不做历史预期计数核对；若加上 `--verify-defaults`，会强制按历史预期
（Full 4977 等）校验，不一致时退出码为 1。

## 4. 研究者私有分数的本地成员判定

这是独立于公开聚合表重建的本地命令。输入 CSV 必须包含（允许额外列，按列名读取）：

```text
sample_id,class,r_pcr,r_q,v_pcr,v_q,c_pcr
```

- `class`：`normal` / `benign` / `malignant`（也接受历史目录名
  `body_of_stomach_normal` / `Benign_lesions` / `Malignant_lesions`）；
- `r_pcr,r_q`：ResNet34 OOF 正确比例与真实类别平均概率；
- `v_pcr,v_q`：ViT-B/16 OOF 正确比例与真实类别平均概率；
- `c_pcr`：CUFIT-LPM OOF 正确比例；
- 分数必须是 `[0, 1]` 内有限数值；NaN/Inf、空值、非数值、越界值会被拒绝；
- `sample_id` 非空且输入内唯一；不写入本仓库任何位置。

默认阈值与历史一致：R/V `pcr >= 0.60` 且 `q >= 0.60`，C `pcr >= 0.50`。

```text
python -m three_way_consensus membership \
  --scores examples/synthetic_scores.csv \
  --out outputs/synthetic_membership.csv \
  --aggregate-out outputs/synthetic_aggregate.json
```

输出：

- `--out`：逐样本 CSV，列为
  `sample_id,class,r_pass,v_pass,c_pass,pass_count,verdict,R,V,C,RV,RC,VC,RVC`；
  `r_pass/v_pass/c_pass` 为 0/1，`verdict` 为 `good`/`middle`/`bad`，子集列 1 表示入选。
  该文件含研究者私有 ID，仅应保存在本地受控目录。
- `--aggregate-out`：不含样本 ID 的安全聚合 JSON（结构同 `reconstruct --format json`，
  另含 `input_rows` 与 `thresholds`）。
- 标准输出：同一份安全聚合 JSON（不含样本 ID）。

可覆盖阈值（仅对本次本地运行生效）：

```text
--r-pcr-min --r-q-min --v-pcr-min --v-q-min --c-pcr-min
```

阈值必须为 `[0,1]` 内有限数值；边界按闭区间 `>=` 判定。例如恰好 `r_pcr=0.60` 且
`r_q=0.60` 时 R 通过，`0.599999` 不通过。

隐私提示：不要把真实分数 CSV、逐样本输出或 `outputs/`、`private/` 目录提交到公开仓库；
`.gitignore` 已忽略这些目录。公开示例只使用 `SYN_` 前缀合成 ID。

## 5. 服务端重新聚合（可复现捕获）

`scripts/capture_aggregates_server_side.py` 是生成安全聚合表的独立标准库脚本。在原始
三份评分表所在服务器上运行，只读取必要的分数与类别列，只输出聚合计数。

只读打印 JSON（不写服务器文件，适合只读远程环境）：

```text
python3 scripts/capture_aggregates_server_side.py \
  --resnet-csv /home/login/data/cle/sunfuxiang/classifyML/outputs_3class_resnet_newnormal/train_sample_grading.csv \
  --vit-csv /home/login/data/cle/sunfuxiang/classifyML/outputs_3class_vit_newnormal/train_sample_grading.csv \
  --cufit-csv /home/login/data/cle/sunfuxiang/CUFIT0613/cufit_lpm_oof_3class_newnormal.csv \
  --stdout --expect-historical
```

`--expect-historical` 会核对三份输入的历史 SHA-256、每份 4,977 行、子集/判定/类别计数
与 grade/pcr-q 等价性（不一致行数为 0）。若在本地副本上复跑并保留历史哈希，可去掉
`--stdout` 改用 `--out-dir outputs/captured/` 写出三份聚合 CSV 与 `capture_metadata.json`。
脚本不接受、也不输出逐样本字段。

本次发布数据捕获时间为 `2026-12-18T10:08:42Z`；三份输入和历史代码哈希见
`docs/PROVENANCE.md` 与 `data/provenance.json`。

## 6. 数据文件与哈希

| 文件 | 行数（含表头） | 内容 |
|---|---:|---|
| `data/joint_pass_masks.csv` | 25 | 24 行类别 × 联合掩码计数 |
| `data/subset_class_counts.csv` | 9 | 8 个子集 × 三类计数 |
| `data/verdict_by_class.csv` | 5 | 3 类 + total 的 good/middle/bad |
| `data/controlled_summary_by_condition.csv` | 21 | 20 行受控验证安全汇总 |
| `data/provenance.json` | — | 来源路径、哈希、阈值、预期计数与安全声明 |
| `data/SHA256SUMS` | 6 | 上述 CSV/JSON 的字节哈希 |

校验哈希：

```text
python -m three_way_consensus validate
```

如果修改了发布数据文件，需重新生成 `data/SHA256SUMS`；校验失败时命令返回非零退出码。
仓库根目录的 `.gitattributes` 指定文本文件使用 LF，以免跨平台换行转换影响来源哈希。

## 7. 退出码与错误

- `0`：成功或校验通过。
- `1`：数据/输入/阈值/校验错误（stderr 输出中文错误信息）。
- argparse 用法错误通常为 `2`。

非有限分数、缺失列、重复 ID、越界阈值等都会在写入最终输出前失败；`membership` 使用
同目录临时文件 + 原子替换，失败时不会留下半成品或覆盖已有输出。
