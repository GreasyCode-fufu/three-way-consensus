# 来源: /home/login/data/cle/sunfuxiang/classifyML/scripts/build_consensus_ablation_manifests.py
# SHA-256: d692ef65a49168ae16ca420e79a8d42a1c2d0d45b7865ed04f970c67cdf46105
# 行号: 164-175
# 说明: 原样摘录的子集规则段。r_rows / v_rows 为 ResNet / ViT 分级 CSV
#       （含 sample_id 与 grade），rates 为 CUFIT CSV 的
#       {sample_id: cufit_lpm_correct_rate}（已校验有限值）。
#       历史 R/V grade in {"A","B","C"} 等价于 pcr>=0.60 且 q>=0.60。

good_r = {sid for sid, row in r_rows.items() if row["grade"].strip() in {"A", "B", "C"}}
good_v = {sid for sid, row in v_rows.items() if row["grade"].strip() in {"A", "B", "C"}}
good_c = {sid for sid, rate in rates.items() if rate >= 0.5}
subsets = {
    "R": good_r,
    "V": good_v,
    "C": good_c,
    "RV": good_r & good_v,
    "RC": good_r & good_c,
    "VC": good_v & good_c,
}
computed_rvc = good_r & good_v & good_c
