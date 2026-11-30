from collections import defaultdict
from math import ceil

PRESERVED = "已签发保留"


def allocate(pending, predicted, margins, available, preserved=None):
    """按待补比例从共享备用池整株分配；preserved 中的已签发盘先锁定原株数，剩余额度重排。"""
    preserved = preserved or {}
    candidates = []
    for row, value, margin in zip(pending, predicted, margins):
        plants = int(row["plants"])
        needed = min(plants, ceil(float(value)) + int(margin))
        reserved = int(preserved.get(row["sample_id"], 0))
        candidates.append((row, float(value), int(margin), needed, reserved, needed / plants))
    reserved_total = sum(item[4] for item in candidates)
    if reserved_total > available:
        raise ValueError("已签发的补苗株数已超过本班备用池额度，无法在保留原签发的前提下重算。")
    available -= reserved_total

    output = []
    for row, value, margin, needed, reserved, ratio in sorted(
        candidates, key=lambda item: (-(item[3] + item[4]), -item[5], -item[3], item[0]["sample_id"])
    ):
        if reserved:
            assigned, decision = reserved, PRESERVED
        else:
            assigned = min(available, needed)
            available -= assigned
            decision = "已配" if assigned == needed else ("部分配苗" if assigned else "待补排")
        output.append(dict(sample_id=row["sample_id"], crop=row["crop"], batch=row["batch"],
                           predicted=round(value, 4), margin=margin,
                           needed=max(needed, reserved), allocated=assigned, decision=decision))
    return output, available


def project_handoff(result, approved):
    groups = defaultdict(lambda: dict(allocated=0, unfilled=0, approved_trays=[], tray_orders=[]))
    for row in result["rows"]:
        group = groups[row["crop"]]
        group["allocated"] += row["allocated"]
        group["unfilled"] += row["needed"] - row["allocated"]
        if row["allocated"]:
            group["tray_orders"].append(dict(tray=row["sample_id"], plants=row["allocated"]))
            if row["sample_id"] in approved:
                group["approved_trays"].append(row["sample_id"])
    for crop, group in groups.items():
        group.update(result.get("buffers", {}).get(crop, {}))
    return dict(rows=result["rows"], crop_orders=dict(groups),
                buffers=result.get("buffers", {}), available=result["remaining"])
