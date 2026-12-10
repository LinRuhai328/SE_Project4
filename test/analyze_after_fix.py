# -*- coding: utf-8 -*-
"""修复后再跑一遍缺陷验证：应当全部不再以“未处理异常”的形式出现。"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "project"))

from ledger import report_export as ex  # noqa: E402
from ledger.models import DomainError  # noqa: E402


def check(no, name, fn, expect_domain_error=True):
    try:
        result = fn()
        print("[{}] {} -> 正常返回 {!r}".format(no, name, result))
        return "ok"
    except DomainError as exc:
        tag = "已转成 DomainError[{}]".format(exc.code) if expect_domain_error else "DomainError"
        print("[{}] {} -> {}".format(no, name, tag))
        return "handled"
    except Exception as exc:  # noqa: BLE001
        print("[{}] {} -> 仍然抛出 {}: {}".format(no, name, type(exc).__name__, exc))
        return "still-buggy"


def main():
    print("=" * 66)
    print("修复后的行为")
    print("=" * 66)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE records (record_id TEXT, ledger_id TEXT, category_id TEXT)")
    conn.execute("INSERT INTO records VALUES ('R-1','LG-1','CAT-FOOD')")
    conn.execute("INSERT INTO records VALUES ('R-2','LG-2','CAT-TRAVEL')")

    n1 = len(ex.export_by_category(conn, "LG-1", "CAT-FOOD"))
    n2 = len(ex.export_by_category(conn, "LG-1", "x' OR '1'='1"))
    print("[F1] SQL 注入 ->", "正常 {} 行 / 注入 {} 行".format(n1, n2),
          "（修复前注入返回全部 2 行）")

    try:
        ex.admin_password()
        print("[F2] 硬编码口令 -> 仍在用默认值")
    except DomainError as exc:
        print("[F2] 硬编码口令 -> 未配置环境变量时报 {}，源码里没有明文".format(exc.code))

    check("F3", "文件句柄", lambda: ex.export_to_file([("a",)], "_tmp_export2.txt"))
    if os.path.exists("_tmp_export2.txt"):
        os.remove("_tmp_export2.txt")
    print("[F4] 除零 -> 空列表返回", ex.average_amount([]))
    check("F5", "缺字段访问", lambda: ex.category_upper({"record_id": "R-1"}))
    check("F6", "写备份失败", lambda: ex.save_backup("/nonexistent_xyz/a.txt", "d"))
    check("F7", "路径穿越", lambda: ex.load_template("../../etc/passwd"))
    check("F8", "字段白名单", lambda: ex.build_where("1=1 OR x", "y"))


if __name__ == "__main__":
    main()
