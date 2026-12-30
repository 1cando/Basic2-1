"""저장소 계층 (파일 I/O 전담).

저장 포맷: JSONL (한 줄 = JSON 객체 1개)
  - transactions.jsonl : 거래 내역
  - categories.jsonl   : 카테고리 목록
  - budgets.jsonl      : 월 예산
  - recurring.jsonl    : 반복 내역 규칙 (보너스)

읽기는 모두 제너레이터(yield)로 한 줄씩 스트리밍하고,
수정/삭제는 '임시 파일에 전체 재작성 → os.replace 로 원자적 교체' 방식을 쓴다.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from .errors import StorageError
from .models import (
    Budget,
    RecurringRule,
    Transaction,
    format_rule_id,
    format_tx_id,
    parse_rule_number,
    parse_tx_number,
)

TRANSACTIONS_FILE = "transactions.jsonl"
CATEGORIES_FILE = "categories.jsonl"
BUDGETS_FILE = "budgets.jsonl"
RECURRING_FILE = "recurring.jsonl"
DATA_FILES: tuple[str, ...] = (TRANSACTIONS_FILE, CATEGORIES_FILE, BUDGETS_FILE, RECURRING_FILE)

DEFAULT_CATEGORIES: tuple[str, ...] = ("food", "transport", "rent", "salary", "etc")


def atomic_write_lines(path: Path, lines: Iterable[str]) -> None:
    """lines 를 임시 파일에 모두 쓴 뒤 os.replace 로 path 를 원자적으로 교체한다.

    쓰는 도중 예외/강제 종료가 나도 원본 파일은 그대로 남는다.
    lines 가 '같은 파일을 읽는 제너레이터'여도 안전하다(원본은 교체 전까지 그대로).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as tmp:
            for line in lines:
                tmp.write(line)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


class JsonlFile:
    """JSONL 파일 하나를 다루는 저수준 헬퍼."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure(self) -> bool:
        """파일이 없으면 빈 파일을 만든다. 새로 만들었으면 True."""
        if self.path.exists():
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.touch()
        except OSError as e:
            raise StorageError(
                f"저장 파일을 만들 수 없습니다: {self.path} ({e.strerror})",
                "--data-dir 경로와 쓰기 권한을 확인하세요.",
            ) from None
        return True

    def stream(self) -> Iterator[dict[str, Any]]:
        """한 줄씩 읽어 dict 로 yield. 파일 전체를 메모리에 올리지 않는다."""
        if not self.path.exists():
            return
        try:
            with self.path.open("r", encoding="utf-8") as f:
                for lineno, line in enumerate(f, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        _warn(f"{self.path.name}:{lineno} 줄이 손상되어 건너뜁니다.")
                        continue
                    if isinstance(data, dict):
                        yield data
        except OSError as e:
            raise StorageError(
                f"파일을 읽을 수 없습니다: {self.path} ({e.strerror})",
                "파일 권한을 확인하거나 backup 폴더에서 복구하세요.",
            ) from None

    def append(self, records: Iterable[dict[str, Any]]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                for record in records:
                    f.write(_dumps(record))
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            raise StorageError(
                f"파일에 쓸 수 없습니다: {self.path} ({e.strerror})",
                "디스크 용량과 쓰기 권한을 확인하세요.",
            ) from None

    def rewrite(self, records: Iterable[dict[str, Any]]) -> None:
        try:
            atomic_write_lines(self.path, (_dumps(r) for r in records))
        except OSError as e:
            raise StorageError(
                f"파일을 갱신할 수 없습니다: {self.path} ({e.strerror})",
                "원본은 변경되지 않았습니다. 쓰기 권한과 디스크 용량을 확인하세요.",
            ) from None


def _dumps(record: dict[str, Any]) -> str:
    return json.dumps(record, ensure_ascii=False) + "\n"


def _warn(message: str) -> None:
    print(f"[경고] {message}", file=sys.stderr)


class TransactionRepository:
    """거래 내역 저장소 (transactions.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / TRANSACTIONS_FILE)

    def ensure(self) -> bool:
        return self.file.ensure()

    def iter_all(self) -> Iterator[Transaction]:
        """저장된 순서대로 거래를 하나씩 yield (스트리밍)."""
        for record in self.file.stream():
            try:
                yield Transaction.from_record(record)
            except (KeyError, ValueError, TypeError):
                _warn(f"잘못된 거래 레코드를 건너뜁니다: {record.get('id', '?')}")

    def next_id(self) -> str:
        last = max((parse_tx_number(tx.id) for tx in self.iter_all()), default=0)
        return format_tx_id(last + 1)

    def get(self, tx_id: str) -> Transaction | None:
        return next((tx for tx in self.iter_all() if tx.id == tx_id), None)

    def add(self, tx: Transaction) -> None:
        self.file.append([tx.to_record()])

    def add_many(self, txs: Iterable[Transaction]) -> None:
        self.file.append(tx.to_record() for tx in txs)

    def rewrite_each(self, transform: Callable[[Transaction], Transaction | None]) -> None:
        """모든 거래에 transform 을 적용해 파일을 원자적으로 재작성한다.

        transform 이 None 을 반환하면 그 거래는 삭제된다.
        """

        def records() -> Iterator[dict[str, Any]]:
            for tx in self.iter_all():
                result = transform(tx)
                if result is not None:
                    yield result.to_record()

        self.file.rewrite(records())

    def replace(self, updated: Transaction) -> bool:
        if self.get(updated.id) is None:
            return False
        self.rewrite_each(lambda tx: updated if tx.id == updated.id else tx)
        return True

    def delete(self, tx_id: str) -> bool:
        if self.get(tx_id) is None:
            return False
        self.rewrite_each(lambda tx: None if tx.id == tx_id else tx)
        return True

    def count_by_category(self, category: str) -> int:
        return sum(1 for tx in self.iter_all() if tx.category == category)


class CategoryStore:
    """카테고리 저장소 (categories.jsonl). 각 줄: {"name": "food"}"""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / CATEGORIES_FILE)

    def ensure(self) -> bool:
        return self.file.ensure()

    def ensure_defaults(self) -> bool:
        """카테고리가 하나도 없으면 기본 카테고리를 생성한다(안 A). 생성했으면 True."""
        if self.names():
            return False
        self.file.rewrite({"name": n} for n in DEFAULT_CATEGORIES)
        return True

    def iter_names(self) -> Iterator[str]:
        for record in self.file.stream():
            name = record.get("name")
            if isinstance(name, str) and name:
                yield name

    def names(self) -> list[str]:
        return list(dict.fromkeys(self.iter_names()))  # 중복 제거, 순서 유지

    def exists(self, name: str) -> bool:
        return any(n == name for n in self.iter_names())

    def add(self, name: str) -> None:
        self.file.append([{"name": name}])

    def remove(self, name: str) -> None:
        self.file.rewrite({"name": n} for n in self.names() if n != name)


class BudgetStore:
    """월 예산 저장소 (budgets.jsonl). 각 줄: {"month": "2024-01", "amount": 500000}"""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / BUDGETS_FILE)

    def ensure(self) -> bool:
        return self.file.ensure()

    def iter_all(self) -> Iterator[Budget]:
        for record in self.file.stream():
            try:
                yield Budget.from_record(record)
            except (KeyError, ValueError, TypeError):
                _warn(f"잘못된 예산 레코드를 건너뜁니다: {record}")

    def get(self, month: str) -> Budget | None:
        found: Budget | None = None
        for budget in self.iter_all():
            if budget.month == month:
                found = budget  # 같은 달이 여러 줄이면 마지막 값이 유효
        return found

    def set(self, budget: Budget) -> None:
        """같은 달 예산은 덮어쓴다(원자적 재작성)."""
        others = [b for b in self.iter_all() if b.month != budget.month]
        merged = sorted([*others, budget], key=lambda b: b.month)
        self.file.rewrite(b.to_record() for b in merged)


class RecurringStore:
    """반복 내역 규칙 저장소 (recurring.jsonl)."""

    def __init__(self, data_dir: Path) -> None:
        self.file = JsonlFile(data_dir / RECURRING_FILE)

    def ensure(self) -> bool:
        return self.file.ensure()

    def iter_all(self) -> Iterator[RecurringRule]:
        for record in self.file.stream():
            try:
                yield RecurringRule.from_record(record)
            except (KeyError, ValueError, TypeError):
                _warn(f"잘못된 반복 내역 레코드를 건너뜁니다: {record.get('id', '?')}")

    def next_id(self) -> str:
        last = max((parse_rule_number(r.id) for r in self.iter_all()), default=0)
        return format_rule_id(last + 1)

    def get(self, rule_id: str) -> RecurringRule | None:
        return next((r for r in self.iter_all() if r.id == rule_id), None)

    def add(self, rule: RecurringRule) -> None:
        self.file.append([rule.to_record()])

    def rewrite_each(self, transform: Callable[[RecurringRule], RecurringRule | None]) -> None:
        """transform 결과로 원자적 재작성. None 이면 삭제."""

        def records() -> Iterator[dict[str, Any]]:
            for rule in self.iter_all():
                result = transform(rule)
                if result is not None:
                    yield result.to_record()

        self.file.rewrite(records())

    def count_by_category(self, category: str) -> int:
        return sum(1 for r in self.iter_all() if r.category == category)
