"""模糊测试：用 hypothesis 对输入解析函数做属性测试。

目标不是验证正确值，而是验证“任何输入都只应该抛 DomainError”，
一旦抛出别的异常，就说明接口契约被破坏、调用方按错误码处理会漏掉这一类。
"""
from __future__ import annotations

import os
import sys
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "project"))

from ledger.models import DomainError, parse_amount, parse_occurred_on  # noqa: E402

SETTINGS = settings(max_examples=300, deadline=None,
                    suppress_health_check=[HealthCheck.function_scoped_fixture])


@SETTINGS
@given(st.text(max_size=20))
def test_parse_amount_only_raises_domain_error(raw: str):
    """任意文本输入，只允许 DomainError，不允许漏出内置异常。"""
    try:
        parse_amount(raw)
    except DomainError:
        pass
    except Exception as exc:  # noqa: BLE001
        pytest.fail("输入 {!r} 抛出了 {}：{}".format(raw, type(exc).__name__, exc))


@SETTINGS
@given(st.sampled_from(["nan", "NaN", "NAN", "inf", "Infinity", "-Infinity",
                        "1e999", "-1e999", "sNaN", "0E-1000", "+0", "-0"]))
def test_parse_amount_special_decimal_values(raw: str):
    """NaN 与无穷这类特殊值，必须转成 DomainError 而不是 InvalidOperation。"""
    try:
        parse_amount(raw)
    except DomainError:
        pass
    except Exception as exc:  # noqa: BLE001
        pytest.fail("输入 {!r} 抛出了 {}：{}".format(raw, type(exc).__name__, exc))


@SETTINGS
@given(st.decimals(allow_nan=True, allow_infinity=True))
def test_parse_amount_decimal_input(value: Decimal):
    """Decimal 对象直接进来时同样要守契约。"""
    try:
        parse_amount(value)
    except DomainError:
        pass
    except Exception as exc:  # noqa: BLE001
        pytest.fail("Decimal({}) 抛出了 {}：{}".format(value, type(exc).__name__, exc))


@SETTINGS
@given(st.integers())
def test_parse_amount_int_input(value: int):
    try:
        parse_amount(value)
    except DomainError:
        pass
    except Exception as exc:  # noqa: BLE001
        pytest.fail("整数 {} 抛出了 {}：{}".format(value, type(exc).__name__, exc))


@SETTINGS
@given(st.text(max_size=20))
def test_parse_date_only_raises_domain_error(raw: str):
    try:
        parse_occurred_on(raw)
    except DomainError:
        pass
    except Exception as exc:  # noqa: BLE001
        pytest.fail("日期输入 {!r} 抛出了 {}：{}".format(raw, type(exc).__name__, exc))


@SETTINGS
@given(st.dates())
def test_parse_date_accepts_past_dates(value: date):
    """过去与今天的日期都应该被接受，且原样返回。"""
    if value > date.today():
        return
    assert parse_occurred_on(value) == value
