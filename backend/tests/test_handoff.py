import pytest

from src.business.handoff import PRESERVED, allocate, project_handoff


def pending_rows():
    return [
        dict(sample_id="T1", crop="鼠尾草", batch="P-1", plants=80),
        dict(sample_id="T2", crop="矮牵牛", batch="P-2", plants=40),
        dict(sample_id="T3", crop="百日菊", batch="P-3", plants=20),
    ]


def test_allocate_uses_per_tray_margins_and_shared_pool():
    predicted = [20.0, 4.0, 1.0]
    margins = [8, 2, 1]  # needed: 28, 6, 2
    output, remaining = allocate(pending_rows(), predicted, margins, 24)
    by_id = {row["sample_id"]: row for row in output}
    # 待补比例 T1=28/80=.35 最高先配；总额度 24，T1 全配 28 不可能 -> T1 得 24，其余待补。
    assert by_id["T1"]["allocated"] == 24 and by_id["T1"]["decision"] == "部分配苗"
    assert by_id["T2"]["allocated"] == 0 and by_id["T2"]["decision"] == "待补排"
    assert remaining == 0
    assert by_id["T1"]["needed"] == 28 and by_id["T1"]["margin"] == 8


def test_preserved_trays_keep_signed_plants_and_remainder_is_reallocated():
    predicted = [20.0, 4.0, 1.0]
    margins = [8, 2, 1]
    # 上一轮已签发 T1 共 18 株；重算额度仍为 24，先锁定 18，剩余 6 株重排。
    output, remaining = allocate(pending_rows(), predicted, margins, 24, preserved={"T1": 18})
    by_id = {row["sample_id"]: row for row in output}
    assert by_id["T1"]["allocated"] == 18 and by_id["T1"]["decision"] == PRESERVED
    assert by_id["T1"]["needed"] >= 18  # 新上界即便收紧，计划数也不低于已签发
    assert remaining == 0
    assert sum(row["allocated"] for row in output) == 24


def test_preserved_overflow_is_rejected():
    with pytest.raises(ValueError, match="已签发"):
        allocate(pending_rows(), [20.0, 4.0, 1.0], [8, 2, 1], 10, preserved={"T1": 18})


def test_project_handoff_carries_buffer_evidence():
    result = dict(
        rows=[
            dict(sample_id="T1", crop="鼠尾草", batch="P-1", predicted=20.0, margin=8,
                 needed=28, allocated=18, decision="部分配苗"),
        ],
        remaining=6,
        buffers={
            "鼠尾草": dict(buffer_rate=0.1, buffer_rule="苗种留出批 90% 分位", evidence_batches=5,
                           referenced_batches=[{"crop": "鼠尾草", "batch": "B-1", "plants": 60,
                                                "shortfall": 6.0, "rate": 0.1}]),
        },
    )
    handoff = project_handoff(result, approved={"T1"})
    group = handoff["crop_orders"]["鼠尾草"]
    assert group["allocated"] == 18 and group["unfilled"] == 10
    assert group["approved_trays"] == ["T1"]
    assert group["referenced_batches"][0]["batch"] == "B-1"
    assert handoff["buffers"]["鼠尾草"]["evidence_batches"] == 5
