# 历史管线纯规则摘录

本目录只保留与三方共识阈值/集合判定直接相关的原始纯逻辑摘录，便于审计规则来源；
不包含任何第三方依赖、训练脚本主体、模型权重/checkpoint、逐样本表、图像或患者信息。

- `kfold_assign_grade_excerpt.py`：摘自远程
  `/home/login/data/cle/sunfuxiang/classifyML/KFold.py`（SHA-256
  `6a9c018bd57d87fef0cb3100a1e4f1ed76ffb53b19109c672107761e719a82bf`）
  的 `assign_grade` 函数（第 1058–1084 行）。
- `build_consensus_ablation_manifests_excerpt.py`：摘自远程
  `/home/login/data/cle/sunfuxiang/classifyML/scripts/build_consensus_ablation_manifests.py`
  （SHA-256
  `d692ef65a49168ae16ca420e79a8d42a1c2d0d45b7865ed04f970c67cdf46105`）
  的子集规则段（第 164–175 行）。

`CUFIT0613/train_cufit_kfold.py` 的聚合逻辑依赖 PyTorch/torchvision/PIL，因此不摘录代码；
其路径、哈希、相关行号与语义见 `docs/PROVENANCE_zh.md`，当前实现见
`three_way_consensus/core.py` 与 `scripts/capture_aggregates_server_side.py`。
