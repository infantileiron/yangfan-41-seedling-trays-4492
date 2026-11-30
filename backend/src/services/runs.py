import logging
from datetime import date

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import select

from src.business.profile import PROFILE
from src.config.settings import Session, redis
from src.constants.workflow import Decision, Stage
from src.models.run import Run
from src.schemas.resources import run_view
from src.services import datasets, reviews
from src.services.audit import record

WAKE_KEY = "workbench:wake"
logger = logging.getLogger(__name__)


def require(db, run_id):
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "计算单不存在。")
    return run


def list_runs():
    with Session() as db:
        return [run_view(run) for run in db.scalars(select(Run).order_by(Run.created_at.desc(), Run.id.desc()))]


def preserved_approval(db, prior_run):
    """取来源计算单已签发的盘与株数，供重算时原样保留。"""
    if prior_run is None:
        return None
    review = reviews.lookup(db, prior_run.id)
    if review is None or review.decision != Decision.APPROVE.value:
        raise HTTPException(422, "只有已签发的计算单才能作为重算来源。")
    if prior_run.status != Stage.SUCCEEDED.value or not prior_run.result:
        raise HTTPException(422, "重算来源计算单缺少成功结果。")
    approved = set(review.samples)
    return {
        row["sample_id"]: row["allocated"]
        for row in prior_run.result["rows"] if row["sample_id"] in approved and row["allocated"] > 0
    }


def submit(body, actor):
    control = PROFILE["parameter"]
    if not control["min"] <= body.parameter <= control["max"]:
        raise HTTPException(422, f"「{control['label']}」超出允许范围。")
    shift_id = body.shift_id or date.today().isoformat()
    with Session.begin() as db:
        datasets.require(db, body.dataset_id)
        existing_shift = db.scalar(select(Run).where(Run.shift_id == shift_id).limit(1))
        if existing_shift is not None and float(existing_shift.parameter) != float(body.parameter):
            raise HTTPException(422, f"班次 {shift_id} 的备用池额度已登记为 {int(existing_shift.parameter)} 株，同班必须一致。")
        prior_run = require(db, body.prior_run_id) if body.prior_run_id else None
        if prior_run is not None and prior_run.shift_id != shift_id:
            raise HTTPException(422, "重算来源计算单与新单不在同一班次，无法合并到同一备用池额度。")
        preserved = preserved_approval(db, prior_run)
        if preserved is not None:
            valid = {row["sample_id"] for row in prior_run.result["rows"]}
            dataset = datasets.require(db, body.dataset_id)
            current = {row["sample_id"] for row in dataset.rows}
            missing = sorted(valid - current)
            if missing:
                raise HTTPException(422, f"新数据缺少已签发盘，无法保留原签发：{', '.join(missing[:5])}")
            if sum(preserved.values()) > int(body.parameter):
                raise HTTPException(422, "已签发株数已超过本次备用池额度，不能在保留原签发的前提下重算。")
        run = Run(dataset_id=body.dataset_id, label=body.label, parameter=body.parameter, actor=actor,
                  shift_id=shift_id, prior_run_id=body.prior_run_id)
        db.add(run)
        db.flush()
        record(db, actor, "run_replanned" if prior_run else "run_queued", run.id)
        response = run_view(run)
    try:
        with redis.pipeline() as commands:
            commands.lpush(WAKE_KEY, run.id)
            commands.ltrim(WAKE_KEY, 0, 99)
            commands.execute()
    except RedisError:
        logger.warning("Redis wake signal failed for %s. Worker will poll the database.", run.id)
    return response
