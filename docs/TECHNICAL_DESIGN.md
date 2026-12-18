# 技术文档

## 从历史实现到公开复现

| 环节 | 历史入口 | 本项目 |
|---|---|---|
| R、V 的分组折外评分 | `classifyML/KFold.py` | 读取已计算的折外分数，复核筛选门槛 |
| C 的冻结特征与线性探针 | `CUFIT0613/train_cufit_kfold.py` | 读取 C 的折外正确比例 |
| 单方、双方、三方交集 | `classifyML/scripts/build_consensus_ablation_manifests.py` | `three_way_consensus/core.py` 和记载于 `historical/` 的原始规则摘录 |
| 下游验证 | `controlled_validation_batch/` | 归档汇总表与来源校验 |

历史入口相对于原服务器项目根目录。完整上游训练代码及依赖仍由研究环境保存。公开代码从折外评分或聚合计数开始执行，计算过程只使用 Python 标准库。

## 两种使用方式

### 公开汇总复现

联合掩码表每行由类别、R/V/C 是否通过及图像数量组成。每个类别有八种掩码，任何子集的类别计数都可以通过对满足对应列条件的掩码计数求和得到。RVC 对应掩码 111，三方均未通过对应 000。部分通过的判定来自另外六种掩码。

```text
python -B -m three_way_consensus reconstruct --format csv
python -B -m three_way_consensus validate
```

### 本地复核逐样本成员资格

输入字段为 `sample_id,class,r_pcr,r_q,v_pcr,v_q,c_pcr`。正确比例和标注类别平均概率取值范围为 0 至 1，且需要有限值。`sample_id` 应在输入表内唯一。不同模型的记录应先按同一内部样本 ID 对齐，并核对类别。

```text
python -B -m three_way_consensus membership --scores examples/synthetic_scores.csv --out outputs/synthetic_membership.csv
```

真实数据的输入和逐样本输出只在受控环境使用。将本地输入和输出放在 Git 忽略的 `private/` 或 `outputs/` 目录，或仓库外目录。服务器侧聚合脚本支持 `--stdout`，可以在原始评分表所在服务器运行并仅取回汇总 JSON。用 `--expect-historical` 可校对所用输入的哈希与历史计数。
