import json

from sqlalchemy import func, select

from migrations.bootstrap import migrate
from src.business.demo import demo_rows, full_rows
from src.business.profile import PROFILE
from src.config.settings import Session, engine
from src.constants.workflow import Role
from src.models.account import Account
from src.models.dataset import Dataset
from src.services.datasets import save_in
from src.utils.csv_data import parse_csv, render_csv
from src.utils.passwords import hash_password

PASSWORD = "Yangfan-demo-2026"
FULL_NAME = "葶芽苗圃_transplant-reserves_2026-11-29_补齐版.csv"


def normalize(rows, columns):
    return parse_csv(render_csv(rows, [column["key"] for column in columns]), columns)


def seed():
    columns = PROFILE["columns"]
    with Session.begin() as db:
        for role in Role:
            email = f"{role.value}@demo.local"
            if db.get(Account, email) is None:
                db.add(Account(email=email, role=role.value, password_hash=hash_password(PASSWORD)))
        db.flush()
        primary, created = save_in(db, PROFILE["seed_name"], normalize(demo_rows(), columns), "seed", audit=False)
        completed, _ = save_in(db, FULL_NAME, normalize(full_rows(), columns), "seed", audit=False)
        return {
            "accounts": db.scalar(select(func.count()).select_from(Account)),
            "datasets": db.scalar(select(func.count()).select_from(Dataset)),
            "rows": len(primary.rows), "checksum": primary.checksum, "created": created,
            "completed_dataset": completed.id,
        }


if __name__ == "__main__":
    migrate(engine)
    print(json.dumps(seed(), ensure_ascii=False))
