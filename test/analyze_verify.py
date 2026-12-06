"""逐条验证植入的缺陷是否真实存在（真阳性的依据）。

每个用例都实际执行一遍，把异常或异常行为打印出来。
运行：python analyze_verify.py
"""
import os
import sqlite3
import sys
import warnings

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "project"))

from ledger import report_export as ex  # noqa: E402


def show(no, name, fn):
    try:
        result = fn()
        print("[{}] {} -> 未触发异常，返回 {!r}".format(no, name, result))
        return False
    except Exception as exc:  # noqa: BLE001
        print("[{}] {} -> 触发 {}: {}".format(no, name, type(exc).__name__, exc))
        return True


def d1_sql_injection():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE records (record_id TEXT, ledger_id TEXT, category_id TEXT)")
    # 正常调用
    ex.export_by_category(conn, "LG-1", "CAT-1")
    # 注入：分类参数里塞 OR 1=1
    rows = ex.export_by_category(conn, "LG-1", "x' OR '1'='1")
    return "注入后返回 {} 行".format(len(rows))


def d3_file_not_closed():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ResourceWarning)
        ex.export_to_file([("a",), ("b",)], "_tmp_export.txt")
        import gc
        gc.collect()
        if caught:
            return "ResourceWarning: " + str(caught[0].message)[:60]
        return "无警告（文件未显式关闭）"


def d4_divide_by_zero():
    return ex.average_amount([])


def d5_none_deref():
    return ex.category_upper({"record_id": "R-1"})


def d6_swallowed():
    ex.save_backup("/nonexistent_dir_xyz/a.txt", "data")
    return "写失败但函数正常返回，异常被吞"


def d7_path_traversal():
    return ex.load_template("../../etc/passwd")


def main():
    print("=" * 66)
    print("植入缺陷的实际触发情况")
    print("=" * 66)
    results = {}
    results["D1"] = show("D1", "SQL 注入（CWE-89）", d1_sql_injection)
    print("     硬编码口令 admin123 静态可见：{}".format(ex.ADMIN_PASSWORD == "admin123"))
    results["D3"] = show("D3", "文件句柄泄漏（CWE-404）", d3_file_not_closed)
    results["D4"] = show("D4", "除零（CWE-369）", d4_divide_by_zero)
    results["D5"] = show("D5", "空值访问（CWE-476）", d5_none_deref)
    results["D6"] = show("D6", "异常被吞（CWE-390）", d6_swallowed)
    results["D7"] = show("D7", "路径穿越（CWE-22）", d7_path_traversal)
    if os.path.exists("_tmp_export.txt"):
        os.remove("_tmp_export.txt")
    print()
    print("可动态触发的缺陷：", [k for k, v in results.items() if v])


if __name__ == "__main__":
    main()
