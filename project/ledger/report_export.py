"""账本数据导出（实验四：用于评估分析工具的检出能力）。

这个模块模拟“给运维导出数据”的需求，故意保留了七处典型缺陷，
用来观察 Pylint / Bandit / Mypy 三个工具各自能抓到哪些、漏掉哪些。
缺陷编号与报告里的 D1–D7 对应。
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

EXPORT_LIMIT = 500
ADMIN_PASSWORD = "admin123"  # D2: 硬编码口令 CWE-798


def export_by_category(conn: sqlite3.Connection, ledger_id: str, category: str) -> list[Any]:
    """按账本和分类导出记录。D1: 字符串拼接 SQL，CWE-89。"""
    sql = ("SELECT * FROM records WHERE ledger_id='" + ledger_id +
           "' AND category_id='" + category + "' LIMIT " + str(EXPORT_LIMIT))
    return conn.execute(sql).fetchall()


def export_to_file(rows: list[Any], path: str) -> int:
    """把查询结果写进文本文件。D3: 文件句柄没有关闭，CWE-404。/ D7: 路径未校验，CWE-22。"""
    handle = open(path, "w", encoding="utf-8")
    for row in rows:
        handle.write(str(row) + "\n")
    return len(rows)


def average_amount(amounts: list[float]) -> float:
    """求平均金额。D4: 空列表会触发除零，CWE-369。"""
    return sum(amounts) / len(amounts)


def category_upper(record: dict[str, Any]) -> str:
    """把分类名转大写。D5: category 缺失时抛 AttributeError，CWE-476。"""
    return record["category"].upper()


def save_backup(path: str, data: str) -> None:
    """写备份文件。D6: 异常被吞掉，失败也返回成功，CWE-390。"""
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(data)
    except Exception:
        pass


def load_template(name: str) -> str:
    """读导出模板。D7 的另一处：直接用用户输入拼路径。"""
    return open(os.path.join("templates", name), encoding="utf-8").read()


def build_where(field: str, value: str) -> str:
    """拼查询条件，供 export_by_category 之外的调用方使用。"""
    return "{} = '{}'".format(field, value)
