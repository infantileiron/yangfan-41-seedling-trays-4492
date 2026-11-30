from itertools import combinations

FEATURES = ("depth", "moisture", "root", "minutes", "plants")


def split_trays(rows):
    groups = [[row for row in rows if row["split"] == split] for split in ("训练", "留出", "待处理")]
    if len(groups[0]) < 40 or len(groups[1]) < 20 or not groups[2]:
        raise ValueError("需要至少 40 个训练盘、20 个整批留出盘和待处理盘。")
    batches = [{row["batch"] for row in group} for group in groups]
    if any(first & second for first, second in combinations(batches, 2)):
        raise ValueError("同一播种批不能跨训练、留出和待处理。")
    for row in rows:
        loss = row["loss"]
        if not float(row["plants"]).is_integer():
            raise ValueError("待起株数必须是整数。")
        if row["split"] == "训练":
            if loss is None or not float(loss).is_integer() or loss > row["plants"]:
                raise ValueError("训练盘历史损耗须为非负整数，且不能超过盘内总株数。")
        elif row["split"] == "留出":
            # 留出实测可能迟到：空值盘暂不参与上界证据，待补齐后重新计算。
            if loss is not None and (not float(loss).is_integer() or loss > row["plants"]):
                raise ValueError("留出实测损耗须为非负整数，且不能超过盘内总株数。")
        elif loss is not None:
            raise ValueError("待处理盘须留空损耗真值。")
    return groups


def measured(rows):
    """留出盘中已经交回实测的记录；未交回的等待补齐后再纳入证据。"""
    return [row for row in rows if row["loss"] is not None]


def matrix(rows):
    return [[row[key] for key in FEATURES] for row in rows]
