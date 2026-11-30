from collections import defaultdict
from math import ceil

from .trays import measured

# 苗种自身的整批留出证据达到该批数，才直接取苗种分位；不足则回退全局保守上界。
DIRECT_BATCH_MIN = 5
# 取 90% 分位作为保守上界：证据仅 5 批时正好落到短缺最严重的那一整批，坏批不被平均掉。
QUANTILE = 0.9


def quantile_higher(values, q):
    """np.quantile(..., method="higher") 的纯 Python 等价，输入为整批证据序列。"""
    ordered = sorted(values)
    index = ceil(q * len(ordered)) - 1
    return ordered[max(0, index)]


def batch_shortfalls(holdout, predictions):
    """同一播种批只算一份证据：按 (苗种, 播种批) 汇总正向短缺，折成每株短缺率。"""
    lookup = {row["sample_id"]: float(value) for row, value in zip(holdout, predictions)}
    totals = defaultdict(lambda: [0.0, 0])  # (苗种, 批) -> [短缺株数, 总株数]
    for row in measured(holdout):
        short, plants = totals[(row["crop"], row["batch"])]
        totals[(row["crop"], row["batch"])] = [short + max(0.0, float(row["loss"]) - lookup[row["sample_id"]]),
                                               plants + int(row["plants"])]
    grouped = defaultdict(list)
    for (crop, batch), (short, plants) in sorted(totals.items()):
        grouped[crop].append({"batch": batch, "plants": plants,
                              "shortfall": round(short, 4), "rate": short / plants if plants else 0.0})
    return grouped


def crop_buffers(holdout, predictions, pending):
    evidence_rows = measured(holdout)
    if not evidence_rows:
        raise ValueError("还没有任何留出批交回实测，无法估算苗种损耗上界，请先补齐留出实测。")
    grouped = batch_shortfalls(holdout, predictions)
    pooled = [item["rate"] for entries in grouped.values() for item in entries]
    pooled_rate = quantile_higher(pooled, QUANTILE)
    pooled_reference = [
        dict(item, crop=owner) for owner in sorted(grouped) for item in grouped[owner]
    ]

    buffers, manifest = {}, {}
    for crop in sorted({row["crop"] for row in pending}):
        entries = grouped.get(crop, [])
        if len(entries) >= DIRECT_BATCH_MIN:
            rate = quantile_higher([item["rate"] for item in entries], QUANTILE)
            rule = "苗种留出批 90% 分位"
            referenced = [dict(item, crop=crop) for item in entries]
        else:
            # 稀有苗种留出批少：不拿小样本硬估，并入全部苗种的整批证据取保守上界。
            rate = pooled_rate
            rule = "全局留出批 90% 分位（苗种证据不足，取保守上界）"
            referenced = pooled_reference
        buffers[crop] = rate
        manifest[crop] = {
            "buffer_rate": round(rate, 6),
            "buffer_rule": rule,
            "evidence_batches": len(entries),
            "referenced_batches": referenced,
        }
    return buffers, manifest
