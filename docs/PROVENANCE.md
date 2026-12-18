# 历史来源与溯源

本文件记录“三方共识”发布包中规则、聚合数据与历史代码的对应关系。所有远程访问均为只读；
读取入口为现有 SSH 别名 `ubuntu-server`，根目录为
`/home/login/data/cle/sunfuxiang`。本发布未使用 GitHub、未提交、未发布，也未修改父目录或远程。

## 1. 发布边界

公开内容只包含：

- 纯规则复现和标准库命令行工具；
- 聚合计数（类别 × 联合掩码、子集 × 类别、判定 × 类别）；
- 受控验证汇总表 `SUMMARY_BY_CONDITION.csv` 的逐字节复制（仅安全汇总值）；
- 历史纯规则函数/规则段的原样摘录与来源哈希；
- 合成样例、测试与中文文档。

未复制：患者标识、真实样本/图像标识、图像文件、逐图概率、逐图路径、组划分文件、模型权重/
checkpoint、凭证、Word 文档、第三方代码或任何逐样本预测表。远程原始逐样本表保留在研究环境。

## 2. 历史代码位置与哈希

以下哈希为 2026-12-18 只读核对值（与历史 `MANIFEST_METADATA.json` 中记录的输入哈希一致）：

| 环节 | 远程路径 | SHA-256 | 相关位置与作用 |
|---|---|---|---|
| R/V 折外分级 | `/home/login/data/cle/sunfuxiang/classifyML/KFold.py` | `6a9c018bd57d87fef0cb3100a1e4f1ed76ffb53b19109c672107761e719a82bf` | 阈值参数第 163–178 行；`pred_correct_rate`/`mean_confidence` 聚合第 995–996、1015–1016 行；`assign_grade` 第 1058–1084 行 |
| C 折外评分 | `/home/login/data/cle/sunfuxiang/CUFIT0613/train_cufit_kfold.py` | `4f23cf4e064871b42d8c322dbddfb12781197088d3ddbea81f0321984c3a5b98` | 轮次种子第 34 行；三次 OOF 均值聚合第 224–243 行；第 155 行起三折/三种子主循环 |
| 子集交集规则 | `/home/login/data/cle/sunfuxiang/classifyML/scripts/build_consensus_ablation_manifests.py` | `d692ef65a49168ae16ca420e79a8d42a1c2d0d45b7865ed04f970c67cdf46105` | 历史默认子集计数第 31–39 行；允许 grade 集合第 40 行；`good_r/good_v/good_c` 与交集第 164–175 行 |
| 受控验证汇总 | `/home/login/data/cle/sunfuxiang/controlled_validation_batch/SUMMARY_BY_CONDITION.csv` | `6a44492f6668515873d32f7f5dbb50f867f446157533888266acfcf8c03e32bc` | 20 行聚合记录；逐字节复制到 `data/controlled_summary_by_condition.csv` |
| R 分级输入 | `/home/login/data/cle/sunfuxiang/classifyML/outputs_3class_resnet_newnormal/train_sample_grading.csv` | `50f179e99e183f54bccdb910d0b3d141b2ee7237fb7a09ff017e42f358485deb` | 4,977 行；仅服务端读取并聚合，未复制 |
| V 分级输入 | `/home/login/data/cle/sunfuxiang/classifyML/outputs_3class_vit_newnormal/train_sample_grading.csv` | `ab6b3e8537599ed391ce5801d174c9c726ff79d6224466adf473f31c5fd18271` | 4,977 行；仅服务端读取并聚合，未复制 |
| C 评分输入 | `/home/login/data/cle/sunfuxiang/CUFIT0613/cufit_lpm_oof_3class_newnormal.csv` | `fd334915e9c296896c796e2874503fb891ed445b2aa9f202c4b367613ebcadd8` | 4,977 行；仅服务端读取并聚合，未复制 |
| 权威 RVC 交叉核对 | `/home/login/data/cle/sunfuxiang/CUFIT0613/consensus3_oof_good_sample_ids.csv` | `3a560fa55ab65ca08ddf742b492393515ba7cc077b710bb232ede5cc3e27dbc8` | 仅用于记录历史交叉核对（计数 2,880）；未用于本次三表 join，未复制 |
| 历史 manifest 元数据 | `/home/login/data/cle/sunfuxiang/classifyML/manifests/consensus_ablation/MANIFEST_METADATA.json` | 未复制 | 只读核对各子集计数、类别计数与输入哈希 |

`latest` 远程代码快照与上表哈希绑定；若后续远程文件变化，应重新核对哈希和计数。

## 3. 阈值与判定规则

历史默认阈值：

- **R（ResNet34）**：`pred_correct_rate >= 0.60` 且 `mean_confidence >= 0.60`。
  `KFold.assign_grade` 中 A/B/C 判级在默认参数下等价于该条件（`grade ∈ {A, B, C}`）；
  D 为任一指标 `< 0.60`，E 为任一指标 `< 0.30`，E 是 D 的严格子集。
- **V（ViT-B/16）**：与 R 相同的 `pred_correct_rate >= 0.60` 且 `mean_confidence >= 0.60`。
- **C（CUFIT-LPM，冻结 DINOv2 线性探针）**：`cufit_lpm_correct_rate >= 0.50`；
  该阈值由 `build_consensus_ablation_manifests.py` 第 166 行施加。

其中 `pred_correct_rate` / `cufit_lpm_correct_rate` 是三轮 OOF 的预测正确比例（PCR）；
`mean_confidence` 是三轮对真实类别概率的平均值（简称 q）。服务端核对确认：
R、V 中 `grade ∈ {A,B,C}` 与 `pcr >= 0.60 且 q >= 0.60` 的不一致行数均为 0。

子集与判定：

- `R = {R通过}`，`V = {V通过}`，`C = {C通过}`；
- `RV = R ∩ V`，`RC = R ∩ C`，`VC = V ∩ C`，`RVC = R ∩ V ∩ C`；
- `Full` 为全部 4,977 个样本；
- `good = RVC`（三方全通过，掩码 `111`），`bad` 为三方全未通过（掩码 `000`），
  `middle` 为其余六种掩码（一或两方通过）。

类别规范名与历史目录对应：

- `body_of_stomach_normal` → `normal`
- `Benign_lesions` → `benign`
- `Malignant_lesions` → `malignant`

历史 `class_indices.json` 的标签映射为 `0=Benign_lesions`、`1=Malignant_lesions`、
`2=body_of_stomach_normal`；服务端从三份输入交叉核对类别一致后只输出聚合计数。

## 4. 服务器端只读聚合过程

2026-12-18 在 `ubuntu-server` 上只读连接三份 grading CSV（**仅这三份**，按 `sample_id`
对齐），核对每份 4,977 行、4,977 个唯一 `sample_id`、三方集合完全一致，且类别一致；
随后聚合为 24 行 `class × (r_pass, v_pass, c_pass)` 计数：

- 三份输入行数：R=4,977，V=4,977，C=4,977；
- 唯一 `sample_id` 数：每份均为 4,977；
- 三方样本集合相等：是；
- 历史 grade 等价性不一致：R=0，V=0；
- 24 个联合掩码计数合计：4,977；
- 逐样本字段（ID、路径、概率等）输出：无。

聚合结果（`data/joint_pass_masks.csv`）重建得到：

| 子集/判定 | 计数 | 与历史预期 |
|---|---:|---|
| Full | 4977 | 一致 |
| R | 3500 | 一致 |
| V | 3474 | 一致 |
| C | 3749 | 一致 |
| RV | 3103 | 一致 |
| RC | 3141 | 一致 |
| VC | 3115 | 一致 |
| RVC = good | 2880 | 一致 |
| middle | 1364 | 一致 |
| bad | 733 | 一致 |

子集 × 类别计数（`data/subset_class_counts.csv`，8 行）和判定 × 类别计数
（`data/verdict_by_class.csv`，4 行）与联合掩码重建逐值一致；完整表见数据文件和
`docs/RELEASE_VALIDATION.md`。历史 `MANIFEST_METADATA.json` 记录的计算 RVC 与权威 RVC
文件双向差集为 0，且与 HQ 训练目录集合一致；本发布仅记录该历史交叉核对及权威文件行数
（去表头 2,880），未复制 ID 清单。

## 5. 受控验证汇总

`data/controlled_summary_by_condition.csv` 是
`controlled_validation_batch/SUMMARY_BY_CONDITION.csv` 的逐字节复制（SHA-256 与远端一致），
共 20 行、仅含 `aggregation_level/origin/experiment/model/subset_type/subset_seed/n_runs/...`
等聚合字段与 mean/std 指标，不含任何样本 ID、图像路径或逐图概率。`validate` 会核对
受控关键条件行的数值（例如 Unified Full/RC/RVC、RandomFull2880、RandomRC2880、
legacy Full/RVC 与 September RC reference）。

## 6. 公开文件哈希与校验

`data/SHA256SUMS` 列出本发布 `data/` 下 CSV/JSON 文件的 SHA-256。运行
`python -m three_way_consensus validate` 会同时检查：

1. `SHA256SUMS` 与文件字节哈希；
2. 联合掩码表结构（3 类 × 8 掩码 = 24 行）及历史预期子集/判定/类别计数；
3. 两个派生聚合表与联合掩码重建的一致性；
4. 受控验证汇总表的 20 行结构、有限数值与关键条件值；
5. `provenance.json` 的来源哈希、阈值、预期计数和安全声明。

纯规则原样摘录见 `historical/README.md`、
`historical/kfold_assign_grade_excerpt.py` 与
`historical/build_consensus_ablation_manifests_excerpt.py`。CUFIT 训练脚本依赖
PyTorch/torchvision/PIL 且产出的是逐样本表，因此不摘录代码，只记录路径、哈希、行号与
当前重实现位置（`three_way_consensus/core.py`、`scripts/capture_aggregates_server_side.py`）。
