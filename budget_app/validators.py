"""입력 검증 함수.

모든 함수는 '문자열 → 정규화된 값'으로 변환하며, 실패하면 ValidationError 를 던진다.
대화형 입력, 옵션 인자, CSV 가져오기가 모두 같은 규칙을 공유한다.
"""

from __future__ import annotations

import re
from datetime import datetime

from .errors import ValidationError
from .models import TX_TYPES, TxType

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def parse_date(value: str) -> str:
    v = value.strip()
    try:
        if not _DATE_RE.match(v):
            raise ValueError
        datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        raise ValidationError(
            f"날짜 형식이 올바르지 않습니다 (YYYY-MM-DD): '{value}'", "예: 2024-01-15"
        ) from None
    return v


def parse_month(value: str) -> str:
    v = value.strip()
    try:
        if not _MONTH_RE.match(v):
            raise ValueError
        datetime.strptime(v, "%Y-%m")
    except ValueError:
        raise ValidationError(
            f"월 형식이 올바르지 않습니다 (YYYY-MM): '{value}'", "예: 2024-01"
        ) from None
    return v


def parse_amount(value: str | int) -> int:
    raw = str(value).strip().replace(",", "")
    try:
        amount = int(raw)
    except ValueError:
        raise ValidationError(
            f"금액은 정수여야 합니다: '{value}'", "예: 15000 (소수점/문자 없이 입력)"
        ) from None
    if amount <= 0:
        raise ValidationError(f"금액은 0보다 커야 합니다: {amount}", "양수 금액을 입력하세요. 예: 15000")
    return amount


def parse_type(value: str) -> TxType:
    v = value.strip().lower()
    if v not in TX_TYPES:
        raise ValidationError(
            f"허용되지 않은 타입입니다: '{value}'", "income 또는 expense 중 하나를 입력하세요."
        )
    return v  # type: ignore[return-value]


def parse_tags(value: str) -> tuple[str, ...]:
    """'a, b,,a' -> ('a', 'b')  (공백 제거, 빈 값/중복 제거, 순서 유지)"""
    tags: list[str] = []
    for part in value.split(","):
        tag = part.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tuple(tags)


def parse_category_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ValidationError("카테고리명이 비어 있습니다.", "예: food")
    if "," in name or len(name) > 30:
        raise ValidationError(
            f"카테고리명이 올바르지 않습니다: '{value}'", "쉼표 없이 30자 이내로 입력하세요."
        )
    return name


def parse_day(value: str | int) -> int:
    raw = str(value).strip().removesuffix("일")
    try:
        day = int(raw)
    except ValueError:
        raise ValidationError(f"날짜(일)는 정수여야 합니다: '{value}'", "1~31 사이 숫자를 입력하세요. 예: 25") from None
    if not 1 <= day <= 31:
        raise ValidationError(f"날짜(일)는 1~31 사이여야 합니다: {day}", "말일로 하려면 31 을 입력하세요(짧은 달은 자동으로 말일).")
    return day


def check_month_range(start: str | None, end: str | None) -> None:
    if start and end and start > end:
        raise ValidationError(f"기간이 올바르지 않습니다: {start} > {end}", "시작 월이 종료 월보다 이전이어야 합니다.")


def parse_memo(value: str) -> str:
    return value.strip()


def check_date_range(date_from: str | None, date_to: str | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise ValidationError(
            f"기간이 올바르지 않습니다: {date_from} > {date_to}",
            "--from 날짜가 --to 날짜보다 이전이어야 합니다.",
        )
