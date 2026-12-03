# -*- coding: utf-8 -*-
"""F12 共用夹具：每用例独立库，并按主链补齐 LOT-玄青21 至「色差待判」。"""
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
from seed import seed_data  # noqa: E402
from services import (  # noqa: E402
    card_svc,
    grade_svc,
    light_svc,
    pad_svc,
    recipe_svc,
    rub_svc,
    wash_svc,
)

LOT = "LOT-玄青21"
ACTOR = "tester"


@pytest.fixture()
def df_db(tmp_path, monkeypatch):
    """db.DATA_DIR 在导入期固化，直接改模块属性，保证每用例隔离。"""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dyefast.sqlite3")
    db.ensure_db()
    seed_data()
    return tmp_path


def build_pending_lot(lot_no: str = LOT) -> dict:
    """走 出厂色卡←色差判级←坯布入厂←轧染开车←染液配方 顺序补齐主链，色差停在待判。"""
    recipe_svc.create_item(
        {"recipe_no": "RC-玄青-E", "lot_no": lot_no, "dye_code": "BLACK-E", "status": "定方"},
        ACTOR,
    )
    pad_svc.create_item(
        {"run_no": "PAD-21", "lot_no": lot_no, "recipe_no": "RC-玄青-E",
         "speed_mpm": 26.0, "status": "已落布"},
        ACTOR,
    )
    wash_svc.create_item(
        {"test_no": "WS-21", "lot_no": lot_no, "grade": 4.0, "status": "达标"}, ACTOR,
    )
    rub_svc.create_item(
        {"test_no": "RB-21", "lot_no": lot_no, "dry_grade": 4.0,
         "wet_grade": 3.5, "status": "达标"}, ACTOR,
    )
    light_svc.create_item(
        {"test_no": "LT-21", "lot_no": lot_no, "hours": 20.0, "grade": 4.0, "status": "达标"},
        ACTOR,
    )
    grade = grade_svc.create_item(
        {"grade_no": "DG-21", "lot_no": lot_no, "de_cmc": 1.1,
         "rank": "待定", "status": "待判"},
        ACTOR,
    )
    card = card_svc.create_item(
        {"card_no": "SC-玄青21", "lot_no": lot_no, "grade_no": "DG-21",
         "status": "草稿色卡"},
        ACTOR,
    )
    return {"grade": grade, "card": card}
