"""集成测试：从命令行入口跑完整链路，验证各模块协作。

选用的集成方式偏向自顶向下：从 cli.main 进入，一路到底层的 SQLite。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "project"))

from ledger.cli import main  # noqa: E402


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr().out.strip()
    return code, (json.loads(out) if out else None)


@pytest.fixture()
def db(tmp_path: Path) -> str:
    return str(tmp_path / "it.db")


def test_full_ledger_flow(db, capsys):
    """一条完整业务链：注册三人 → 建账本 → 邀请 → 记账 → 审核 → 更正 → 结算。"""
    code, owner = run(capsys, "--db", db, "user", "add",
                      "--email", "o@nju.edu.cn", "--name", "甲")
    assert code == 0
    code, admin = run(capsys, "--db", db, "user", "add",
                      "--email", "a@nju.edu.cn", "--name", "乙")
    code, member = run(capsys, "--db", db, "user", "add",
                       "--email", "m@nju.edu.cn", "--name", "丙")
    assert code == 0

    code, lg = run(capsys, "--db", db, "ledger", "create",
                   "--owner", owner["user_id"], "--name", "家庭账本", "--type", "shared")
    lid = lg["ledger_id"]
    assert lg["type"] == "shared"

    code, inv1 = run(capsys, "--db", db, "member", "invite", "--ledger", lid,
                     "--user", owner["user_id"], "--email", "a@nju.edu.cn",
                     "--role", "admin")
    run(capsys, "--db", db, "member", "accept", "--token", inv1["token"],
        "--user", admin["user_id"])
    code, inv2 = run(capsys, "--db", db, "member", "invite", "--ledger", lid,
                     "--user", owner["user_id"], "--email", "m@nju.edu.cn",
                     "--role", "member")
    run(capsys, "--db", db, "member", "accept", "--token", inv2["token"],
        "--user", member["user_id"])

    code, members = run(capsys, "--db", db, "member", "list", "--ledger", lid)
    assert len(members) == 3

    code, cat = run(capsys, "--db", db, "category", "add", "--ledger", lid,
                    "--user", owner["user_id"], "--name", "餐饮")

    code, rec = run(capsys, "--db", db, "record", "add", "--ledger", lid,
                    "--user", member["user_id"], "--direction", "expense",
                    "--amount", "40.00", "--date", "2026-10-05",
                    "--category", cat["category_id"])
    rid = rec["record_id"]
    assert rec["state"] == "draft"

    code, sub = run(capsys, "--db", db, "record", "submit", "--ledger", lid,
                    "--user", member["user_id"], "--record", rid,
                    "--operation-id", "IT-1")
    assert sub["state"] == "pending"

    code, appr = run(capsys, "--db", db, "record", "approve", "--ledger", lid,
                     "--user", admin["user_id"], "--record", rid,
                     "--expect", "pending")
    assert appr["state"] == "approved"

    code, corr = run(capsys, "--db", db, "record", "correct", "--ledger", lid,
                     "--user", member["user_id"], "--record", rid,
                     "--amount", "45.00", "--date", "2026-10-05", "--reason", "补记")
    code, new_rec = run(capsys, "--db", db, "record", "approve-correction",
                        "--ledger", lid, "--user", owner["user_id"],
                        "--correction", corr["correction_id"])
    assert new_rec["amount"] == "45.00"

    code, summary = run(capsys, "--db", db, "query", "summary", "--ledger", lid,
                        "--period", "2026-10")
    assert summary["expense"] == "45.00"

    code, settled = run(capsys, "--db", db, "settle", "run", "--ledger", lid,
                        "--user", owner["user_id"], "--period", "2026-10",
                        "--today", "2026-11-04")
    assert settled["created"] is True
    assert settled["expense"] == "45.00"

    code, hist = run(capsys, "--db", db, "settle", "history", "--ledger", lid,
                     "--period", "2026-10")
    assert len(hist) == 1

    code, audit = run(capsys, "--db", db, "query", "audit", "--ledger", lid,
                      "--user", owner["user_id"], "--limit", "30")
    actions = {a["action"] for a in audit}
    assert {"create_ledger", "submit", "approve", "settle"} <= actions


def test_integration_error_propagates_as_json(db, capsys):
    """接口层错误要以 JSON 返回，不能把堆栈抛给调用方。"""
    code, owner = run(capsys, "--db", db, "user", "add",
                      "--email", "x@nju.edu.cn", "--name", "甲")
    code, lg = run(capsys, "--db", db, "ledger", "create",
                   "--owner", owner["user_id"], "--name", "个人", "--type", "personal")
    code, payload = run(capsys, "--db", db, "record", "add", "--ledger",
                        lg["ledger_id"], "--user", owner["user_id"],
                        "--amount", "-1", "--date", "2026-10-01",
                        "--category", "CAT-none")
    assert code == 2
    assert payload["error"] == "AMOUNT_NOT_POSITIVE"
