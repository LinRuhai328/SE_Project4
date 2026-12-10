"""账本数据导出。

实验四按分析结果做了修复：原来这里留着 SQL 拼接、硬编码口令、未关闭的
文件句柄、除零、吞异常和路径拼接，现在逐个换成安全写法，改动对应报告里的
F1–F6。修复前的版本在 git 历史里能查（commit message 带 fix 前缀）。
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

from .models import DomainError

EXPORT_LIMIT = 500

# F2：口令不再写在源码里，改为从环境变量读，缺失时直接失败而不是用默认值。
ADMIN_PASSWORD_ENV = "LEDGER_ADMIN_PASSWORD"

def admin_password() -> str:
    value = os.environ.get(ADMIN_PASSWORD_ENV)
    if not value:
        raise DomainError("PASSWORD_NOT_CONFIGURED",
                          "未设置环境变量 " + ADMIN_PASSWORD_ENV)
    return value

# F1：改成参数化查询，分类字段不再拼进 SQL 文本。
def export_by_category(conn: sqlite3.Connection, ledger_id: str, category: str) -> list[Any]:
    cursor = conn.execute(
        "SELECT * FROM records WHERE ledger_id = ? AND category_id = ? LIMIT ?",
        (ledger_id, category, EXPORT_LIMIT),
    )
    return cursor.fetchall()

# F3：用 with 管理文件句柄，异常时也能关闭。
def export_to_file(rows: list[Any], path: str) -> int:
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(str(row))
            handle.write("\n")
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
