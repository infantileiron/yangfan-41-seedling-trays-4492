import pytest

from src.business.algorithm import analyze
from src.business.demo import demo_rows, full_rows
from src.business.trays import split_trays


def base_rows():
    rows = []
    for index in range(45):
        rows.append(dict(sample_id=f"T{index}", split="训练", batch=f"TB-{index % 3}", crop="鼠尾草",
                         plants=32, depth=40, moisture=60, root=.5, minutes=30, loss=4))
    for index in range(24):
        rows.append(dict(sample_id=f"H{index}", split="留出", batch=f"HB-{index % 4}", crop="鼠尾草",
                         plants=32, depth=40, moisture=60, root=.5, minutes=30, loss=3))
    rows.append(dict(sample_id="P1", split="待处理", batch="PB-1", crop="鼠尾草",
                     plants=32, depth=40, moisture=60, root=.5, minutes=30, loss=None))
    return rows


def test_late_holdout_loss_may_be_blank():
    rows = base_rows()
    rows[45]["loss"] = None  # 一个留出盘实测迟到
    source, holdout, pending = split_trays(rows)
    assert len(holdout) == 24 and len(pending) == 1


def test_over_capacity_holdout_loss_rejected():
    rows = base_rows()
    rows[45]["loss"] = 99
    with pytest.raises(ValueError, match="留出实测损耗"):
        split_trays(rows)


def test_pending_loss_must_stay_blank():
    rows = base_rows()
    rows[-1]["loss"] = 1
    with pytest.raises(ValueError, match="待处理盘须留空"):
        split_trays(rows)


def test_cross_split_batch_overlap_rejected():
    rows = base_rows()
    rows[-1]["batch"] = "HB-0"
    with pytest.raises(ValueError, match="同一播种批不能跨"):
        split_trays(rows)


def test_demo_pair_shares_pending_and_differs_only_in_late_holdout():
    late, complete = demo_rows(), full_rows()
    late_map = {row["sample_id"]: row for row in late}
    complete_map = {row["sample_id"]: row for row in complete}
    pending_ids = {row["sample_id"] for row in late if row["split"] == "待处理"}
    assert pending_ids == {row["sample_id"] for row in complete if row["split"] == "待处理"}
    blank = [sample for sample, row in late_map.items() if row["split"] == "留出" and row["loss"] is None]
    assert blank and all(complete_map[sample]["loss"] is not None for sample in blank)


def test_replan_keeps_signed_tray_through_full_pipeline():
    first = analyze(demo_rows(), 24)
    approved = next(row for row in first["rows"] if row["allocated"] > 0)
    preserved = {approved["sample_id"]: approved["allocated"]}
    replanned = analyze(full_rows(), 24, preserved=preserved)
    kept = next(row for row in replanned["rows"] if row["sample_id"] == approved["sample_id"])
    assert kept["allocated"] == approved["allocated"] and kept["decision"] == "已签发保留"
    assert sum(row["allocated"] for row in replanned["rows"]) == 24
    # 补齐后证据批数从 4 升到 5，备苗清单仍带参考批。
    assert all(entry["referenced_batches"] for entry in replanned["buffers"].values())
