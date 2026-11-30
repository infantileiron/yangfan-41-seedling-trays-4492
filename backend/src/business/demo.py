from random import Random

CROPS = ("鼠尾草", "矮牵牛", "百日菊")
# 当班开始时该留出批的实测尚未交回，补齐后重新导入完整数据并重算。
LATE_BATCH = "H-1"


def build_rows(rng):
    rows = []
    for split, tag, count in (("训练", "T", 250), ("留出", "H", 90), ("待处理", "P", 6)):
        for index in range(count):
            if tag == "P":
                plants, depth, moisture, root, minutes = [
                    (72, 25, 91, .22, 72), (64, 30, 89, .31, 55), (48, 32, 77, .39, 65),
                    (40, 49, 58, .70, 34), (48, 65, 44, .79, 40), (32, 58, 48, .83, 20)
                ][index]
                loss = None
            else:
                plants = rng.choice((32, 48, 64, 72, 96))
                depth, moisture, root, minutes = (
                    rng.uniform(22, 72), rng.uniform(22, 96), rng.uniform(.15, .9), rng.uniform(10, 100))
                rate = min(.37, .012 + .14 * (moisture > 77 and root < .43) + .055 * (depth < 35)
                           + .04 * (minutes > 65) + .045 * (root < .32) + .05 * (moisture < 35 and root < .55))
                loss = sum(rng.random() < rate for _ in range(plants))
            rows.append(dict(sample_id=f"TY-{tag}{index + 1:02d}", split=split, batch=f"{tag}-{index % 5 + 1}",
                             crop=CROPS[index % 3], plants=plants, depth=depth, moisture=moisture, root=root,
                             minutes=minutes, loss=loss))
    return rows


def full_rows():
    """所有留出批均已交回实测的完整数据，用于迟到记录补齐后的重算。"""
    return build_rows(Random(411129))


def demo_rows():
    """当班版本：一个留出批的实测迟到，先置空，待补齐后用 full_rows 重新导入。"""
    rows = full_rows()
    for row in rows:
        if row["split"] == "留出" and row["batch"] == LATE_BATCH:
            row["loss"] = None
    return rows
