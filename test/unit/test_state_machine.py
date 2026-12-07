"""单元测试：记录状态机（实验四 2.2 选定的子功能）。

覆盖对象是 models.ALLOWED_TRANSITIONS、TransactionRecord.transition
以及 RecordService 的五个状态迁移方法。
"""
from __future__ import annotations

import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "project"))

from ledger import DomainError, RecordState, Store, LedgerService, RecordService, LedgerType, RoleType  # noqa: E402
from ledger.models import ALLOWED_TRANSITIONS, TransactionRecord  # noqa: E402


@pytest.fixture()
def world():
    store = Store(":memory:")
    ledgers = LedgerService(store)
    records = RecordService(store)
    owner = ledgers.register("o@nju.edu.cn", "甲")
    admin = ledgers.register("a@nju.edu.cn", "乙")
    member = ledgers.register("m@nju.edu.cn", "丙")
    lg = ledgers.create_ledger(owner.user_id, "测试账本", LedgerType.SHARED)
    inv = ledgers.invite(lg.ledger_id, owner.user_id, "a@nju.edu.cn", RoleType.ADMIN)
    ledgers.accept_invite(inv.token, admin.user_id)
    inv = ledgers.invite(lg.ledger_id, owner.user_id, "m@nju.edu.cn", RoleType.MEMBER)
    ledgers.accept_invite(inv.token, member.user_id)
    cat = ledgers.add_category(lg.ledger_id, owner.user_id, "餐饮")
    yield store, ledgers, records, (owner, admin, member), lg, cat
    store.close()


def make_record(state):
    rec = TransactionRecord(
        record_id="R-test", ledger_id="LG-test", user_id="U-test",
        direction="expense", amount=1, occurred_on=date(2026, 10, 1),
        category_id="CAT-test",
    )
    rec.state = state
    return rec


# ---------------------------------------------------------------- 迁移表


def test_transition_table_covers_all_states():
    """六个状态都要在表里出现，一个不能漏。"""
    assert set(ALLOWED_TRANSITIONS.keys()) == set(RecordState)


@pytest.mark.parametrize("src,dst", [
    (RecordState.DRAFT, RecordState.PENDING),
    (RecordState.PENDING, RecordState.APPROVED),
    (RecordState.PENDING, RecordState.REJECTED),
    (RecordState.PENDING, RecordState.WITHDRAWN),
    (RecordState.REJECTED, RecordState.PENDING),
    (RecordState.WITHDRAWN, RecordState.PENDING),
    (RecordState.APPROVED, RecordState.VOIDED),
])
def test_legal_transitions(src, dst):
    rec = make_record(src)
    rec.transition(dst)
    assert rec.state == dst


@pytest.mark.parametrize("src,dst", [
    (RecordState.DRAFT, RecordState.APPROVED),
    (RecordState.DRAFT, RecordState.VOIDED),
    (RecordState.APPROVED, RecordState.DRAFT),
    (RecordState.VOIDED, RecordState.PENDING),
    (RecordState.REJECTED, RecordState.APPROVED),
])
def test_illegal_transitions_rejected(src, dst):
    rec = make_record(src)
    with pytest.raises(DomainError) as exc:
        rec.transition(dst)
    assert exc.value.code == "STATE_ILLEGAL"


def test_voided_is_terminal():
    """作废之后没有任何合法去向。"""
    rec = make_record(RecordState.VOIDED)
    for target in RecordState:
        if target == RecordState.VOIDED:
            continue
        assert not rec.can_transition_to(target)


def test_can_transition_to_matches_table():
    for src in RecordState:
        rec = make_record(src)
        for dst in RecordState:
            assert rec.can_transition_to(dst) == (dst in ALLOWED_TRANSITIONS[src])


# ---------------------------------------------------------------- 服务层

