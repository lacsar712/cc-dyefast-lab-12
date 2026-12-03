# -*- coding: utf-8 -*-
"""F12 失败测甲 · card_svc：色差待判禁封出厂色卡，封样闸与封样集合。

围绕 LOT-玄青21 走 出厂色卡→色差判级→坯布入厂→轧染开车→染液配方。
本测当前必须先红：card_svc 写口不看 dye_gate 闸门，待判也能封成已封样。
"""
import pytest

from conftest import LOT, build_pending_lot
from db import connect
from services import card_svc, grade_svc
from services import dye_gate


def _card_row(card_id: int) -> dict:
    with connect() as conn:
        r = conn.execute("SELECT * FROM shade_card WHERE id=?", (card_id,)).fetchone()
    return dict(r)


def _sealed_rows(lot_no: str = LOT) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM shade_card WHERE lot_no=? AND status='已封样' ORDER BY id",
            (lot_no,),
        ).fetchall()
    return [dict(r) for r in rows]


def test_pending_grade_card_cannot_be_sealed(df_db):
    """色差仍待判时，封样写口必须拒，色卡停在草稿，色差保持待判，不新增已封样。"""
    built = build_pending_lot()
    card = built["card"]

    assert dye_gate.can_seal_card(LOT)["ok"] is False
    with pytest.raises(ValueError):
        card_svc.update_status(card["id"], "已封样", "联读员甲")

    assert _card_row(card["id"])["status"] == "草稿色卡"
    assert grade_svc.get_item(built["grade"]["id"])["status"] == "待判"
    assert _sealed_rows() == []


def test_seal_refuses_with_reason_visible_in_gate(df_db):
    """拒因写在联读条：封样被拒原因须与 dye_gate 联读阻断里的待判条同文可对。"""
    built = build_pending_lot()
    with pytest.raises(ValueError) as exc:
        card_svc.update_status(built["card"]["id"], "已封样", "联读员甲")
    reason = str(exc.value)
    blockers = dye_gate.explain_blockers(LOT)
    assert "待判" in reason
    assert reason in blockers  # 拒因直接取自联读条，联读屏与写口一致


def test_judged_pass_lot_seals_once_and_ledger_records(df_db):
    """判级落 A 级已判后可封；封样入染程切流账册，正式集只保留一份已封样。"""
    built = build_pending_lot()
    grade_svc.adjudge(built["grade"]["id"], "A级", "判级员")
    assert dye_gate.can_seal_card(LOT)["ok"] is True

    sealed = card_svc.update_status(built["card"]["id"], "已封样", "联读员甲")
    assert sealed["status"] == "已封样"

    rows = _sealed_rows()
    assert len(rows) == 1
    with connect() as conn:
        ledgers = conn.execute(
            "SELECT * FROM seal_ledger WHERE lot_no=? ORDER BY id", (LOT,)
        ).fetchall()
    assert len(ledgers) == 1
    led = dict(ledgers[0])
    assert led["lot_no"] == LOT
    assert led["card_id"] == built["card"]["id"]
    assert led["grade_no"] == "DG-21"
    assert led["rank"] == "A级"


def test_sealed_set_excludes_pending_after_failed_attempt(df_db):
    """待判偷封失败后，正式封样集合不得把该批算进去；过关只核已封样不新增。"""
    built = build_pending_lot()
    with pytest.raises(ValueError):
        card_svc.update_status(built["card"]["id"], "已封样", "联读员甲")

    sealed_set = card_svc.sealed_items()
    assert all(r["lot_no"] != LOT for r in sealed_set)
    before = len(sealed_set)
    # 再次刷新读取，集合不应因失败尝试而增长
    assert len(card_svc.sealed_items()) == before


def test_existing_judged_seed_card_still_sealed(df_db):
    """种子里 LOT-靛蓝07 的已封样必须仍被正式集读到（只剔待判，不误伤合规封样）。"""
    sealed = card_svc.sealed_items()
    indigo = [r for r in sealed if r["lot_no"] == "LOT-靛蓝07"]
    assert len(indigo) == 1
    assert indigo[0]["status"] == "已封样"


def test_create_cannot_bypass_seal_gate_with_sealed_status(df_db):
    """新建口不得用 status=已封样 绕过封样闸与账册。"""
    build_pending_lot()
    with pytest.raises(ValueError):
        card_svc.create_item(
            {"card_no": "SC-BYPASS-21", "lot_no": LOT, "grade_no": "DG-21",
             "status": "已封样"},
            "旁路写入",
        )
    assert _sealed_rows() == []
    with connect() as conn:
        ledgers = conn.execute(
            "SELECT COUNT(*) AS c FROM seal_ledger WHERE lot_no=?", (LOT,)
        ).fetchone()["c"]
    assert ledgers == 0
