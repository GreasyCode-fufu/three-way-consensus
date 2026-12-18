# 隐私与发布边界

## 1. 明确不包含的内容

本仓库任何位置都不包含：

- 患者信息、患者 ID、`patient_id`、`leakage_group_id` 或临床元数据；
- 真实样本 ID、图像文件、图像路径、检查号/study ID；
- 逐图预测、逐图概率、逐折/逐轮预测表；
- 模型权重、checkpoint、优化器状态；
- 凭证、密钥、SSH 配置、token、Word 文档；
- 第三方代码或第三方权重。

`historical/` 仅包含项目自身纯规则函数的短摘录；`data/` 仅包含汇总计数与受控验证汇总。
来源记录中的远程路径都是**文件级来源路径**（脚本/CSV/元数据），不是逐图路径。

## 2. 合成数据

`examples/synthetic_scores.csv` 与 `examples/synthetic_scores_nonfinite.csv` 使用
`SYN_` 前缀合成 ID，仅覆盖阈值边界、八种掩码与非有限值场景，不对应任何历史样本。
测试中的 `CAP_`、`SYN_` ID 也是合成数据。

## 3. 私有分数本地处理

`python -m three_way_consensus membership`：

- 只读用户指定的本地 `--scores` CSV；
- 只在用户指定的 `--out` 写出逐样本成员 CSV（私有）；
- `--aggregate-out` 和标准输出只包含聚合计数与阈值，不含 `sample_id`；
- 不发起网络请求、不读取环境中的远程配置、不上传数据；
- 输入/输出路径相同时拒绝；写入采用同目录临时文件 + 原子替换，失败时不留半成品。

输出目录 `outputs/`、`private/` 已在 `.gitignore` 中忽略。发布示例和文档不包含真实私有
分数的运行结果。

## 4. 服务端只读聚合

`scripts/capture_aggregates_server_side.py`：

- 只连接三份 grading CSV 的必要列，按 `sample_id` 对齐后立即聚合；
- 输出只有类别 × 掩码计数、子集 × 类别计数、判定 × 类别计数与元数据；
- 元数据只含行数、唯一 ID 计数、来源文件哈希与聚合计数，不含任何 ID 值或图像路径；
- `--stdout` 适合只读服务器，仅取回安全聚合 JSON；`--out-dir` 同样只写聚合文件。

## 5. 自动化审计

`tests/test_privacy.py` 会检查：

1. 仓库内不存在 `.pth/.pt/.ckpt/.bin/.docx/.jpg/.png/.zip` 等禁止分发文件类型；
2. 本地 Git 元数据、缓存和私有输出不计入公开文件扫描；
3. 所有文本文件不匹配历史样本 ID 形态（`S_` 后跟 6 位以上十六进制）；
4. `data/` 下 CSV 表头不含 `sample_id`、`patient_id`、`image_path`、
   `probability` 等逐样本列；
5. `examples/` 的样本 ID 全部以 `SYN_` 开头；
6. `data/provenance.json` 声明 `row_level_data_exported=false` 且隐私标志全为 false。

`python -m three_way_consensus validate` 还会检查受控验证汇总表列集合精确等于安全汇总列，
并核对来源哈希与本地复制一致。

## 6. 发布前人工复查清单

- `data/` 仅有四个 CSV、`provenance.json`、`SHA256SUMS`；
- `examples/` 仅含合成输入；
- `historical/` 仅含两段纯规则摘录和来源说明；
- 文档中出现的数字均为聚合计数/比例或来源哈希；
- 提交清单排除真实数据、权重和 Word 文档；
- 若需再分发真实逐样本输出，必须先获得独立的数据治理审批并保持私有。
