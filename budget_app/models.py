"""데이터 모델 계층.

파일 I/O나 출력과 무관한 순수 데이터 구조만 정의한다.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

TxType = Literal["income", "expense"]
TX_TYPES: tuple[str, ...] = ("income", "expense")
ID_PREFIX = "TX-"
RULE_PREFIX = "RC-"


class TransactionRecord(TypedDict):
    """transactions.jsonl 한 줄의 JSON 구조 (저장 포맷 계약)."""

    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str
    tags: list[str]


def format_tx_id(number: int) -> str:
    return f"{ID_PREFIX}{number:06d}"


def parse_tx_number(tx_id: str) -> int:
    """'TX-000012' -> 12. 형식이 다르면 0."""
    if tx_id.startswith(ID_PREFIX) and tx_id[len(ID_PREFIX):].isdigit():
        return int(tx_id[len(ID_PREFIX):])
    return 0


@dataclass(frozen=True)
class Transaction:
    """거래 내역 1건."""

    id: str
    type: TxType
    date: str  # YYYY-MM-DD
    amount: int  # 양수 정수
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    @property
    def month(self) -> str:
        return self.date[:7]

    @property
    def sort_key(self) -> tuple[str, int]:
        """최신순 정렬 기준: 날짜 → 같은 날이면 나중에 등록된 id."""
        return (self.date, parse_tx_number(self.id))

    def to_record(self) -> TransactionRecord:
        return {
            "id": self.id,
            "type": self.type,
            "date": self.date,
            "amount": self.amount,
            "category": self.category,
            "memo": self.memo,
            "tags": list(self.tags),
        }

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> "Transaction":
        tx_type = str(data["type"])
        if tx_type not in TX_TYPES:
            raise ValueError(f"unknown type: {tx_type}")
        amount = int(data["amount"])
        if amount <= 0:
            raise ValueError("amount must be positive")
        return cls(
            id=str(data["id"]),
            type=tx_type,  # type: ignore[arg-type]
            date=str(data["date"]),
            amount=amount,
            category=str(data["category"]),
            memo=str(data.get("memo") or ""),
            tags=tuple(str(t) for t in (data.get("tags") or [])),
        )


def format_rule_id(number: int) -> str:
    return f"{RULE_PREFIX}{number:04d}"


def parse_rule_number(rule_id: str) -> int:
    """'RC-0003' -> 3. 형식이 다르면 0."""
    if rule_id.startswith(RULE_PREFIX) and rule_id[len(RULE_PREFIX):].isdigit():
        return int(rule_id[len(RULE_PREFIX):])
    return 0


@dataclass(frozen=True)
class RecurringRule:
    """반복 내역 규칙 (예: 매월 25일 월급, 매월 5일 월세).

    applied 에는 이미 거래를 생성한 달(YYYY-MM)을 기록해 같은 달에 두 번 생성하지 않는다.
    """

    id: str
    type: TxType
    category: str
    amount: int
    day: int  # 1~31. 그 달에 없는 날짜(예: 2월 31일)는 말일로 맞춘다.
    memo: str = ""
    tags: tuple[str, ...] = ()
    start: str | None = None  # YYYY-MM, None 이면 제한 없음
    end: str | None = None  # YYYY-MM, None 이면 제한 없음
    applied: tuple[str, ...] = ()

    def active_in(self, month: str) -> bool:
        return (self.start is None or self.start <= month) and (self.end is None or month <= self.end)

    def date_for(self, month: str) -> str:
        year, mon = (int(x) for x in month.split("-"))
        last_day = calendar.monthrange(year, mon)[1]
        return f"{month}-{min(self.day, last_day):02d}"

    def to_transaction(self, tx_id: str, month: str) -> Transaction:
        return Transaction(
            id=tx_id,
            type=self.type,
            date=self.date_for(month),
            amount=self.amount,
            category=self.category,
            memo=self.memo,
            tags=self.tags,
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "category": self.category,
            "amount": self.amount,
            "day": self.day,
            "memo": self.memo,
            "tags": list(self.tags),
            "start": self.start,
            "end": self.end,
            "applied": list(self.applied),
        }

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> "RecurringRule":
        tx_type = str(data["type"])
        if tx_type not in TX_TYPES:
            raise ValueError(f"unknown type: {tx_type}")
        amount, day = int(data["amount"]), int(data["day"])
        if amount <= 0 or not 1 <= day <= 31:
            raise ValueError("invalid amount/day")
        return cls(
            id=str(data["id"]),
            type=tx_type,  # type: ignore[arg-type]
            category=str(data["category"]),
            amount=amount,
            day=day,
            memo=str(data.get("memo") or ""),
            tags=tuple(str(t) for t in (data.get("tags") or [])),
            start=data.get("start") or None,
            end=data.get("end") or None,
            applied=tuple(str(m) for m in (data.get("applied") or [])),
        )


@dataclass
class ApplyResult:
    """반복 내역 적용 결과."""

    month: str
    created: list[Transaction] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Budget:
    """월 예산."""

    month: str  # YYYY-MM
    amount: int

    def to_record(self) -> dict[str, Any]:
        return {"month": self.month, "amount": self.amount}

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> "Budget":
        return cls(month=str(data["month"]), amount=int(data["amount"]))


@dataclass(frozen=True)
class TransactionFilter:
    """검색/내보내기 조건. None 인 항목은 조건에서 제외된다."""

    date_from: str | None = None
    date_to: str | None = None
    category: str | None = None
    type: TxType | None = None
    keyword: str | None = None
    tag: str | None = None

    def matches(self, tx: Transaction) -> bool:
        if self.date_from and tx.date < self.date_from:
            return False
        if self.date_to and tx.date > self.date_to:
            return False
        if self.category and tx.category != self.category:
            return False
        if self.type and tx.type != self.type:
            return False
        if self.keyword and self.keyword.lower() not in tx.memo.lower():
            return False
        if self.tag and self.tag not in tx.tags:
            return False
        return True


@dataclass
class MonthlySummary:
    """월별 요약 결과."""

    month: str
    income: int = 0
    expense: int = 0
    count: int = 0
    top_expenses: list[tuple[str, int]] = field(default_factory=list)
    budget: int | None = None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def has_data(self) -> bool:
        return self.count > 0

    @property
    def usage_rate(self) -> float | None:
        if not self.budget:
            return None
        return self.expense / self.budget * 100

    @property
    def over_budget(self) -> bool:
        return self.budget is not None and self.expense > self.budget


@dataclass
class ImportResult:
    """CSV 가져오기 결과."""

    imported: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
