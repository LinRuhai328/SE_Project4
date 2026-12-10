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


# F4：空列表不再除零。
def average_amount(amounts: list[float]) -> float:
    if not amounts:
        return 0.0
    return sum(amounts) / len(amounts)


# F5：缺字段时给出可判断的错误，而不是把 KeyError 抛给调用方。
def category_upper(record: dict[str, Any]) -> str:
    name = record.get("category")
    if not isinstance(name, str):
        raise DomainError("CATEGORY_MISSING", "记录缺少 category 字段")
    return name.upper()


# F6：异常不再被吞，转成统一的 DomainError 并保留原因。
def save_backup(path: str, data: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(data)
    except OSError as exc:
        raise DomainError("BACKUP_FAILED", "备份写入失败：" + str(exc)) from exc


# F7：模板名只允许单层文件名，挡掉 ../ 这类穿越。
def load_template(name: str) -> str:
    if not name or name != os.path.basename(name) or name.startswith("."):
        raise DomainError("TEMPLATE_NAME_INVALID", "模板名只能是文件名：" + repr(name))
    with open(os.path.join("templates", name), encoding="utf-8") as handle:
        return handle.read()


# F8：字段名走白名单，值改为参数占位符。
ALLOWED_FIELDS = frozenset({"category_id", "user_id", "ledger_id", "direction"})


def build_where(field: str, value: str) -> tuple[str, tuple[str, ...]]:
    if field not in ALLOWED_FIELDS:
        raise DomainError("FIELD_NOT_ALLOWED", "不支持的查询字段：" + field)
    return field + " = ?", (value,)
