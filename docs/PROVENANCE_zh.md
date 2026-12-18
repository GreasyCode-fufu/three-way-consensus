# 数据与代码来源

历史项目位于原研究环境的 `sunfuxiang` 目录。`data/provenance.json` 保存聚合所用的三个评分文件、核心程序路径、来源哈希、阈值和预期计数。已纳入本仓库的数据文件可通过 `data/SHA256SUMS` 校验。

- **折外聚合**来自 `classifyML/outputs_3class_resnet_newnormal/train_sample_grading.csv`、`classifyML/outputs_3class_vit_newnormal/train_sample_grading.csv` 与 `CUFIT0613/cufit_lpm_oof_3class_newnormal.csv`。原始评分在服务器上按内部样本 ID 关联，导出时只保留类别和掩码计数。
- **历史代码**中，ResNet34 和 ViT-B/16 的分组预测与判定见 `classifyML/KFold.py`，CUFIT-LPM 聚合见 `CUFIT0613/train_cufit_kfold.py`。三分类共识子集由 `classifyML/scripts/build_consensus_ablation_manifests.py` 重建，可与 `CUFIT0613/consensus3_oof_good_sample_ids.csv` 的归档成员核对。
- **受控汇总**来自 `controlled_validation_batch/SUMMARY_BY_CONDITION.csv`。不同来源的历史参考行、统一训练行与随机抽样条件由字段区分。开题报告的主要结论采用统一受控比较。
