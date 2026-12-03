# -*- coding: utf-8 -*-
"""F12 失败测丙 · grade_svc 判级态 + dye_gate 联读锁：并发双成。

当前必须先红：
1. grade_svc 无判级落锤口，已判凭证没有切流账册、可被回刷；
2. 同一坯布批两端联读员并发点封样会双双成功（无同窗封样锁）。
"""
import threading

import pytest

from conftest import LOT, build_pending_lot
from db import connect
from services import card_svc, grade_svc
from services import dye_gate


def test_adjudge_moves_pending_to_judged(df_db):
    """判级落锤：待判 → 已判，写入等级，rank=待定 被实档替换。"""
    built = build_pending_lot()
    out = grade_svc.adjudge(built["grade"]["id"], "A级", "判级员")
    assert out["status"] == "已判"
    assert out["rank"] == "A级"
    assert grade_svc.get_item(built["grade"]["id"])["status"] == "已判"


def test_adjudged_grade_is_locked_against_rewrite(df_db):
    """已判凭证写入染程切流账册并拒回刷：第二次判级必须拒，原档不变。"""
    built = build_pending_lot()
    first = grade_svc.adjudge(built["grade"]["id"], "A级", "判级员")
    assert first["status"] == "已判"

    with pytest.raises(ValueError):
        grade_svc.adjudge(built["grade"]["id"], "退染", "他人")
    again = grade_svc.get_item(built["grade"]["id"])
    assert again["rank"] == "A级"
    assert again["status"] == "已判"

    # 通用状态写口同样不得回刷已判凭证
    with pytest.raises(ValueError):
        grade_svc.update_status(built["grade"]["id"], "待判", "他人")
    assert grade_svc.get_item(built["grade"]["id"])["status"] == "已判"

    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM grade_ledger WHERE grade_id=? ORDER BY id",
            (built["grade"]["id"],),
        ).fetchall()
    assert len(rows) == 1
    assert dict(rows[0])["rank"] == "A级"


def test_adjudge_rejects_illegal_rank(df_db):
    """工程形态（色差档）须择定且合法，乱档不得落锤。"""
    built = build_pending_lot()
    with pytest.raises(ValueError):
        grade_svc.adjudge(built["grade"]["id"], "S级", "判级员")
    assert grade_svc.get_item(built["grade"]["id"])["status"] == "待判"


def test_concurrent_seal_only_one_wins(df_db):
    """争用：两端联读员对同一待判转已判批并发点封样，只许一成。"""
    built = build_pending_lot()
    grade_svc.adjudge(built["grade"]["id"], "A级", "判级员")
    card_id = built["card"]["id"]

    barrier = threading.Barrier(2)
    results: list[dict] = []
    errors: list[BaseException] = []

    def worker(actor: str) -> None:
        try:
            barrier.wait()
            out = card_svc.update_status(card_id, "已封样", actor)
            results.append({"actor": actor, "status": out["status"]})
        except BaseException as exc:  # noqa: BLE001 - 争用负方必须抛错而非静默
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=("联读员甲",))
    t2 = threading.Thread(target=worker, args=("联读员乙",))
    t1.start(); t2.start()
    t1.join(); t2.join()

    with connect() as conn:
        sealed = conn.execute(
            "SELECT COUNT(*) AS c FROM shade_card WHERE lot_no=? AND status='已封样'",
            (LOT,),
        ).fetchone()["c"]
        ledgers = conn.execute(
            "SELECT COUNT(*) AS c FROM seal_ledger WHERE lot_no=?", (LOT,)
        ).fetchone()["c"]

    assert len(results) == 1, f"并发双成：成功 {len(results)} 份"
    assert len(errors) == 1
    assert sealed == 1
    assert ledgers == 1  # 同窗封样档禁止并写两份


def test_concurrent_seal_blocked_while_pending(df_db):
    """色差仍待判时并发点封样：两端都必须被拦，零封样零账册。"""
    built = build_pending_lot()
    card_id = built["card"]["id"]

    barrier = threading.Barrier(2)
    errors: list[BaseException] = []
    wins = []

    def worker(actor: str) -> None:
        try:
            barrier.wait()
            wins.append(card_svc.update_status(card_id, "已封样", actor))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=("联读员甲",))
    t2 = threading.Thread(target=worker, args=("联读员乙",))
    t1.start(); t2.start()
    t1.join(); t2.join()

    assert wins == []
    assert len(errors) == 2
    assert dye_gate.can_seal_card(LOT)["ok"] is False
    with connect() as conn:
        sealed = conn.execute(
            "SELECT COUNT(*) AS c FROM shade_card WHERE lot_no=? AND status='已封样'",
            (LOT,),
        ).fetchone()["c"]
        ledgers = conn.execute(
            "SELECT COUNT(*) AS c FROM seal_ledger WHERE lot_no=?", (LOT,)
        ).fetchone()["c"]
    assert sealed == 0
    assert ledgers == 0
