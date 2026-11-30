from fastapi import HTTPException
from sqlalchemy import select

from src.constants.workflow import Decision
from src.models.run import Run


def _review_of(db, run_id):
    from src.services import reviews  # 延迟导入，避免与 reviews 模块形成循环依赖
    return reviews.lookup(db, run_id)


def issued_by_shift(db, shift_id):
    """同班所有已签发计算单的发出株数台账，按盘号保留最大株数（重算保留不重复计数）。"""
    ledger = {}
    runs = db.scalars(select(Run).where(Run.shift_id == shift_id)).all()
    for run in runs:
        review = _review_of(db, run.id)
        if review is None or review.decision != Decision.APPROVE.value or not run.result:
            continue
        approved = set(review.samples)
        for row in run.result["rows"]:
            sample = row["sample_id"]
            if sample in approved and row["allocated"] > 0:
                ledger[sample] = max(ledger.get(sample, 0), row["allocated"])
    return ledger


def check_shift_quota(db, run, requested_samples):
    """同班并发签发时，所有计算单合起来的发出苗不得超过该班备用池额度。"""
    requested = list(dict.fromkeys(requested_samples))
    allocations = {
        row["sample_id"]: row["allocated"]
        for row in run.result["rows"] if row["sample_id"] in set(requested)
    }
    missing = sorted(set(requested) - set(allocations))
    if missing:
        raise HTTPException(422, f"勾选的盘不属于本次计算结果：{', '.join(missing[:5])}")
    if any(plants <= 0 for plants in allocations.values()):
        raise HTTPException(422, "待补排或零株数的盘不能签发，请先补排或改选已配盘。")

    prior_approved = set()
    if run.prior_run_id:
        prior_review = _review_of(db, run.prior_run_id)
        if prior_review and prior_review.decision == Decision.APPROVE.value:
            prior_approved = set(prior_review.samples)

    ledger = issued_by_shift(db, run.shift_id)
    # 来源单签发过的盘在重算单里属于同一盘延续，按最大株数去重，不算重复签发。
    duplicate = set(ledger) & set(allocations) - prior_approved
    if duplicate:
        raise HTTPException(409, f"盘号已在本班其他计算单签发：{', '.join(sorted(duplicate)[:5])}")

    projected = {**ledger, **{sample: max(ledger.get(sample, 0), plants) for sample, plants in allocations.items()}}
    total = sum(projected.values())
    quota = int(run.parameter)
    if total > quota:
        raise HTTPException(422, f"本次签发后本班将发出 {total} 株，超过备用池额度 {quota} 株。")
    return total, quota
