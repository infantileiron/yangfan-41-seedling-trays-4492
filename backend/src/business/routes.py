from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Decision, Stage
from src.services.quota import issued_by_shift
from src.services.reviews import lookup
from src.services.runs import require
from .handoff import project_handoff

router = APIRouter()


@router.get("/domain/transplant-reserves/{run_id}", summary="按苗种备苗单")
def get_handoff(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "实算完成后才能查询业务交接单。")
        review = lookup(db, run_id)
        approved = set(review.samples) if review and review.decision == Decision.APPROVE.value else set()
        payload = project_handoff(run.result, approved)
        ledger = issued_by_shift(db, run.shift_id)
        issued_total = sum(ledger.values())
        quota = int(run.parameter)
        payload.update(
            shift_id=run.shift_id,
            shift_quota=quota,
            shift_issued=issued_total,
            shift_remaining=quota - issued_total,
            issued_trays=dict(sorted(ledger.items())),
        )
        return payload
