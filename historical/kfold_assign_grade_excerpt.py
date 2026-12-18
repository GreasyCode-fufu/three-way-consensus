# 来源: /home/login/data/cle/sunfuxiang/classifyML/KFold.py
# SHA-256: 6a9c018bd57d87fef0cb3100a1e4f1ed76ffb53b19109c672107761e719a82bf
# 行号: 1058-1084
# 说明: 原样摘录的纯函数；args 需提供 grade_a_acc / grade_a_conf /
#       grade_b_acc / grade_b_conf / grade_e_acc / grade_e_conf /
#       grade_d_acc / grade_d_conf（历史默认分别为 0.95/0.95、0.85/0.85、
#       0.30/0.30、0.60/0.60）。当这些阈值保持历史默认时，
#       grade in {"A","B","C"} 等价于 pred_correct_rate >= 0.60 且
#       mean_confidence >= 0.60。


def assign_grade(pred_correct_rate, mean_confidence, args):
    """
    五级分级: A / B / C / D / E

    判级顺序（先判高质量再判低质量，C 为默认）:
      A → B → E → D → C

    A: 核心高纯样本 (correct_rate >= 0.95 AND confidence >= 0.95)
    B: 高质量样本 (correct_rate >= 0.85 AND confidence >= 0.85)
    E: 强疑似噪声 (correct_rate < 0.30 OR confidence < 0.30)
    D: 低质量/高不确定 (correct_rate < 0.60 OR confidence < 0.60)
    C: 中间/边界样本 (其余)
    """
    if (pred_correct_rate >= args.grade_a_acc and
            mean_confidence >= args.grade_a_conf):
        return 'A'
    elif (pred_correct_rate >= args.grade_b_acc and
          mean_confidence >= args.grade_b_conf):
        return 'B'
    elif (pred_correct_rate < args.grade_e_acc or
          mean_confidence < args.grade_e_conf):
        return 'E'
    elif (pred_correct_rate < args.grade_d_acc or
          mean_confidence < args.grade_d_conf):
        return 'D'
    else:
        return 'C'
