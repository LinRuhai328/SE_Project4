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


def test_submit_moves_draft_to_pending(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    assert rec.state == RecordState.DRAFT
    result = records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U1")
    assert result.record.state == RecordState.PENDING


def test_submit_twice_is_idempotent(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    first = records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U2")
    second = records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U2")
    assert second.repeated is True
    assert first.record.record_id == second.record.record_id


def test_approve_after_submit(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U3")
    approved = records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    assert approved.state == RecordState.APPROVED


def test_approve_without_submit_rejected(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    with pytest.raises(DomainError):
        records.approve(lg.ledger_id, admin.user_id, rec.record_id)


def test_reject_then_resubmit(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U4")
    records.reject(lg.ledger_id, admin.user_id, rec.record_id, "金额不对")
    again = records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U5")
    assert again.record.state == RecordState.PENDING


def test_withdraw_then_resubmit(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U6")
    records.withdraw(lg.ledger_id, member.user_id, rec.record_id)
    again = records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U7")
    assert again.record.state == RecordState.PENDING


def test_void_approved_record(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-U8")
    records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    voided = records.void(lg.ledger_id, admin.user_id, rec.record_id, "重复录入")
    assert voided.state == RecordState.VOIDED


def test_void_draft_rejected(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    with pytest.raises(DomainError):
        records.void(lg.ledger_id, admin.user_id, rec.record_id, "测试")


# ---------------------------------------------------------------- 更正与查询


def test_correction_creates_new_version(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-C1")
    records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    corr = records.propose_correction(lg.ledger_id, member.user_id, rec.record_id,
                                      "15.00", date(2026, 10, 1), "小票看错")
    new_rec = records.approve_correction(lg.ledger_id, owner.user_id, corr.correction_id)
    assert new_rec.version == 2
    assert str(new_rec.amount) == "15.00"


def test_correction_rejected_keeps_original(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-C2")
    records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    corr = records.propose_correction(lg.ledger_id, member.user_id, rec.record_id,
                                      "15.00", date(2026, 10, 1), "试试")
    result = records.reject_correction(lg.ledger_id, owner.user_id,
                                       corr.correction_id, "不同意")
    assert result.status.value == "rejected"
    assert str(store.get_record(rec.record_id).amount) == "10.00"


def test_only_one_pending_correction(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-C3")
    records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    records.propose_correction(lg.ledger_id, member.user_id, rec.record_id,
                               "15.00", date(2026, 10, 1), "第一次")
    with pytest.raises(DomainError) as exc:
        records.propose_correction(lg.ledger_id, owner.user_id, rec.record_id,
                                   "20.00", date(2026, 10, 1), "第二次")
    assert exc.value.code == "CORRECTION_PENDING"


def test_history_of_returns_versions(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-C4")
    records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    corr = records.propose_correction(lg.ledger_id, member.user_id, rec.record_id,
                                      "15.00", date(2026, 10, 1), "改一下")
    new_rec = records.approve_correction(lg.ledger_id, owner.user_id, corr.correction_id)
    chain = records.history_of(rec.record_id)
    assert len(chain) == 2
    assert chain[-1].record_id == new_rec.record_id


def test_list_pending_excludes_own(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    r1 = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                              date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, r1.record_id, "OP-C5")
    r2 = records.create_draft(lg.ledger_id, admin.user_id, "expense", "20.00",
                              date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, admin.user_id, r2.record_id, "OP-C6")
    pending = records.list_pending(lg.ledger_id, admin.user_id)
    assert len(pending) == 1
    assert pending[0].record_id == r1.record_id


def test_locked_period_blocks_transition(world):
    from ledger import SettlementService
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    rec = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                               date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, rec.record_id, "OP-C7")
    records.approve(lg.ledger_id, admin.user_id, rec.record_id)
    settle = SettlementService(store)
    settle.settle(lg.ledger_id, admin.user_id, "2026-10", today=date(2026, 11, 4))
    with pytest.raises(DomainError) as exc:
        records.void(lg.ledger_id, admin.user_id, rec.record_id, "锁月后作废")
    assert exc.value.code in {"PERIOD_LOCKED", "STATE_ILLEGAL"}


def test_txn_no_conflict(world):
    store, ledgers, records, users, lg, cat = world
    owner, admin, member = users
    r1 = records.create_draft(lg.ledger_id, member.user_id, "expense", "10.00",
                              date(2026, 10, 1), cat.category_id)
    records.submit(lg.ledger_id, member.user_id, r1.record_id, "OP-C8")
    r2 = records.create_draft(lg.ledger_id, member.user_id, "expense", "20.00",
                              date(2026, 10, 1), cat.category_id)
    r2.txn_no = r1.txn_no
    store.update_record(r2)
    with pytest.raises(DomainError) as exc:
        records.submit(lg.ledger_id, member.user_id, r2.record_id, "OP-C9")
    assert exc.value.code == "TXN_DUPLICATED"
