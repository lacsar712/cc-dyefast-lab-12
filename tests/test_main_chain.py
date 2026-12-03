# -*- coding: utf-8 -*-
from pathlib import Path
import sys
BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from seed import seed_data
import db
from db import ensure_db, health_snapshot, table_status_histogram
from services import cloth_svc, card_svc
from services.dye_gate import explain_blockers, can_seal_card, snapshot
from services.policy import validate_status, policy_bundle


def _isolate(tmp_path, monkeypatch):
    # db.DATA_DIR/DB_PATH 在导入期固化，须同时改模块属性，保证用例间隔离
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dyefast.sqlite3")


def test_cloth_seed(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    ensure_db(); seed_data()
    assert cloth_svc.list_items()
    assert table_status_histogram("cloth_lot").get("已点收", 0) >= 1


def test_blockers_autumn(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    ensure_db(); seed_data()
    reasons = explain_blockers("LOT-秋香03")
    assert any("退染" in r or "未达标" in r for r in reasons)
    assert can_seal_card("LOT-秋香03")["ok"] is False


def test_indigo_seal_ok(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    ensure_db(); seed_data()
    assert can_seal_card("LOT-靛蓝07")["ok"] is True
    snap = snapshot("LOT-靛蓝07")
    assert snap["flags"]["grade_ok"] is True


def test_policy_card_status(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    ensure_db(); seed_data()
    assert "seal_gates" in policy_bundle()
    validate_status("shade_card", "草稿色卡")
    # 靛蓝07批已有封样（一批一封）；用其判级号在无封样批上验证状态流转
    item = card_svc.create_item(
        {"card_no": "SC-TEST-9", "lot_no": "LOT-靛蓝07", "grade_no": "DG-01", "status": "草稿色卡"},
        "tester",
    )
    # 该批已封样，第二张卡封样须被封样闸拦下
    import pytest
    with pytest.raises(ValueError):
        card_svc.update_status(item["id"], "已封样", "tester")
    # 非封样状态流转不受影响
    assert card_svc.update_status(item["id"], "作废", "tester")["status"] == "作废"
    health = health_snapshot()
    assert health["counts"]["cloth_lot"] >= 1
