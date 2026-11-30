import pytest
from fastapi import HTTPException

from src.constants.workflow import Decision
from src.services import quota, reviews
from src.services.quota import check_shift_quota, issued_by_shift


class FakeRun:
    def __init__(self, run_id, shift_id, parameter, result_rows, prior_run_id=None):
        self.id = run_id
        self.shift_id = shift_id
        self.parameter = parameter
        self.result = {"rows": result_rows}
        self.prior_run_id = prior_run_id


class FakeReview:
    def __init__(self, run_id, samples, decision=Decision.APPROVE.value):
        self.run_id = run_id
        self.samples = samples
        self.decision = decision


class FakeScalarResult:
    def __init__(self, items):
        self.items = items

    def all(self):
        return list(self.items)


class FakeDB:
    def __init__(self, runs, reviews):
        self.runs = runs
        self.reviews = reviews

    def scalars(self, statement):
        return FakeScalarResult(self.runs)


def row(sample, allocated):
    return dict(sample_id=sample, crop="鼠尾草", batch="P-1", predicted=5.0, margin=1,
                needed=6, allocated=allocated, decision="已配")


@pytest.fixture
def review_lookup(monkeypatch):
    def install(items):
        monkeypatch.setattr(reviews, "lookup",
                            lambda db, run_id: next((r for r in items if r.run_id == run_id), None))
    return install


def test_concurrent_approvals_must_fit_shared_shift_pool(review_lookup):
    first = FakeRun("r1", "2026-11-30", 24, [row("A", 10), row("B", 14)])
    review_lookup([FakeReview("r1", ["A"])])
    # 已在 r1 签发 A=10，剩余额度 14；再签 B=14 正好打满。
    total, quota_value = check_shift_quota(FakeDB([first], []), first, ["B"])
    assert (total, quota_value) == (24, 24)

    second = FakeRun("r2", "2026-11-30", 24, [row("C", 5)])
    review_lookup([FakeReview("r1", ["A", "B"])])
    # 同班台账已发 24，再发 5 株必须拒绝。
    with pytest.raises(HTTPException) as exc:
        check_shift_quota(FakeDB([first, second], []), second, ["C"])
    assert exc.value.status_code == 422 and "超过备用池额度" in exc.value.detail


def test_duplicate_tray_across_runs_is_rejected_but_replan_is_deduped(review_lookup):
    first = FakeRun("r1", "2026-11-30", 24, [row("A", 10)])
    review_lookup([FakeReview("r1", ["A"])])
    other = FakeRun("rx", "2026-11-30", 24, [row("A", 10)])
    with pytest.raises(HTTPException) as exc:
        check_shift_quota(FakeDB([first, other], []), other, ["A"])
    assert exc.value.status_code == 409

    # 重算单保留来源单的 A，属于同一盘，允许且不重复计数。
    replan = FakeRun("r2", "2026-11-30", 24, [row("A", 10), row("B", 8)], prior_run_id="r1")
    review_lookup([FakeReview("r1", ["A"])])
    total, _ = check_shift_quota(FakeDB([first, replan], []), replan, ["A", "B"])
    assert total == 18

    # 只勾选来源盘 A 的子集（仅 A）也应被视为延续，而不是重复签发。
    total_only_a, _ = check_shift_quota(FakeDB([first, replan], []), replan, ["A"])
    assert total_only_a == 10


def test_zero_allocation_tray_cannot_be_signed(review_lookup):
    run = FakeRun("r1", "2026-11-30", 24, [{**row("Z", 0), "decision": "待补排"}])
    review_lookup([])
    with pytest.raises(HTTPException, match="不能签发"):
        check_shift_quota(FakeDB([run], []), run, ["Z"])


def test_ledger_takes_max_allocation_per_tray(review_lookup):
    runs = [
        FakeRun("r1", "2026-11-30", 24, [row("A", 10)]),
        FakeRun("r2", "2026-11-30", 24, [row("A", 12)]),
    ]
    review_lookup([FakeReview("r1", ["A"]), FakeReview("r2", ["A"])])
    assert issued_by_shift(FakeDB(runs, []), "2026-11-30") == {"A": 12}
