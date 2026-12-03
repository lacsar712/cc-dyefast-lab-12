# -*- coding: utf-8 -*-
"""F12 失败测乙 · dye_gate：联读齐套灯不得把色差待判亮成可封。

当前必须先红：尚无面向封样席的齐套灯口径，联读屏只能靠人工拼 blockers，
待判批存在被前端点成绿灯的缺口。
"""
from conftest import LOT, build_pending_lot
from services import card_svc, grade_svc
from services import dye_gate


def test_seal_lamp_red_when_grade_pending(df_db):
    """色差待判时齐套灯必须红，且给出与联读条一致的拒因。"""
    build_pending_lot()
    lamp = dye_gate.seal_lamp(LOT)
    assert lamp["lot_no"] == LOT
    assert lamp["sealable"] is False
    assert lamp["lamp"] == "red"
    assert any("待判" in r for r in lamp["reasons"])
    # 灯与既有联读口径同源，不允许两套判断
    assert lamp["reasons"] == dye_gate.explain_blockers(LOT)


def test_seal_lamp_green_only_after_judged_pass(df_db):
    """判级落 A 级已判后灯才转绿；转绿前任何状态都不许亮可封。"""
    built = build_pending_lot()
    assert dye_gate.seal_lamp(LOT)["sealable"] is False

    grade_svc.adjudge(built["grade"]["id"], "A级", "判级员")
    lamp = dye_gate.seal_lamp(LOT)
    assert lamp["sealable"] is True
    assert lamp["lamp"] == "green"
    assert lamp["reasons"] == []


def test_seal_lamp_red_for_reject_rank(df_db):
    """退染已判也不得亮绿灯。"""
    built = build_pending_lot()
    grade_svc.adjudge(built["grade"]["id"], "退染", "判级员")
    lamp = dye_gate.seal_lamp(LOT)
    assert lamp["sealable"] is False
    assert lamp["lamp"] == "red"
    assert any("退染" in r for r in lamp["reasons"])


def test_lamp_agrees_with_card_write_gate(df_db):
    """灯红时写口必拒、灯绿时写口可成：联读屏与判级条/写口不得对不上。"""
    built = build_pending_lot()
    assert dye_gate.seal_lamp(LOT)["sealable"] is False
    try:
        card_svc.update_status(built["card"]["id"], "已封样", "联读员甲")
        raised = False
    except ValueError:
        raised = True
    assert raised is True

    grade_svc.adjudge(built["grade"]["id"], "B级", "判级员")
    assert dye_gate.seal_lamp(LOT)["sealable"] is True
    ok = card_svc.update_status(built["card"]["id"], "已封样", "联读员甲")
    assert ok["status"] == "已封样"


def test_lamp_stage_status_matches_grade_detail(df_db):
    """灯位附带的色差判级态必须与 grade_svc 判级详情逐字一致。"""
    built = build_pending_lot()
    lamp = dye_gate.seal_lamp(LOT)
    grade = grade_svc.get_item(built["grade"]["id"])
    assert lamp["grade_status"] == grade["status"] == "待判"

    grade_svc.adjudge(built["grade"]["id"], "A级", "判级员")
    lamp2 = dye_gate.seal_lamp(LOT)
    grade2 = grade_svc.get_item(built["grade"]["id"])
    assert lamp2["grade_status"] == grade2["status"] == "已判"
    assert lamp2["rank"] == grade2["rank"] == "A级"
