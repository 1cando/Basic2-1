"""서비스 계층 (비즈니스 규칙).

CLI 와 파일 포맷 모두에 의존하지 않는다. 저장소를 받아서 규칙을 적용하고
모델 객체를 돌려준다. 출력 문구는 CLI 계층의 책임이다.
"""

from __future__ import annotations

import csv
import heapq
import io
import shutil
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from .decorators import measure_time
from .errors import AppError, NotFoundError, StorageError, ValidationError
from .models import (
    ApplyResult,
    Budget,
    ImportResult,
    MonthlySummary,
    RecurringRule,
    Transaction,
    TransactionFilter,
    TxType,
    format_tx_id,
    parse_tx_number,
)
from .storage import (
    DATA_FILES,
    BudgetStore,
    CategoryStore,
    RecurringStore,
    TransactionRepository,
    atomic_write_lines,
)
from .validators import check_month_range, parse_amount, parse_date, parse_memo, parse_tags, parse_type

CSV_COLUMNS: tuple[str, ...] = ("date", "type", "category", "amount", "memo", "tags")
CSV_REQUIRED: tuple[str, ...] = ("date", "type", "category", "amount")


def _newest_first(txs: Iterator[Transaction], limit: int | None) -> list[Transaction]:
    """최신순 정렬.

    limit 이 있으면 heapq.nlargest 로 '상위 N개만' 메모리에 유지한다(O(N) 메모리).
    limit 이 없으면 조건에 맞는 항목만 모아 정렬한다.
    """
    if limit is not None:
        return heapq.nlargest(limit, txs, key=lambda tx: tx.sort_key)
    return sorted(txs, key=lambda tx: tx.sort_key, reverse=True)


class CategoryService:
    def __init__(
        self,
        categories: CategoryStore,
        transactions: TransactionRepository,
        recurring: RecurringStore | None = None,
    ) -> None:
        self.categories = categories
        self.transactions = transactions
        self.recurring = recurring

    def list(self) -> list[str]:
        return self.categories.names()

    def require(self, name: str) -> str:
        """등록된 카테고리인지 확인한다."""
        if not self.categories.exists(name):
            available = ", ".join(self.categories.names()) or "(없음)"
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: '{name}'",
                f"사용 가능: {available} / 새 카테고리는 'category add {name}' 로 등록하세요.",
            )
        return name

    def add(self, name: str) -> None:
        if self.categories.exists(name):
            raise ValidationError(f"이미 존재하는 카테고리입니다: '{name}'", "category list 로 목록을 확인하세요.")
        self.categories.add(name)

    def remove(self, name: str, replace_with: str | None = None) -> tuple[int, int]:
        """카테고리 삭제. 거래나 반복 내역이 사용 중이면 replace_with 없이는 삭제를 막는다.

        반환값: (대체 카테고리로 옮겨진 거래 수, 옮겨진 반복 내역 수)
        """
        if not self.categories.exists(name):
            raise NotFoundError(f"존재하지 않는 카테고리입니다: '{name}'", "category list 로 목록을 확인하세요.")
        tx_in_use = self.transactions.count_by_category(name)
        rules_in_use = self.recurring.count_by_category(name) if self.recurring else 0
        if tx_in_use or rules_in_use:
            if replace_with is None:
                used = [f"거래 {tx_in_use}건" if tx_in_use else "", f"반복 내역 {rules_in_use}건" if rules_in_use else ""]
                raise ValidationError(
                    f"'{name}' 카테고리를 사용하는 {', '.join(u for u in used if u)}이 있어 삭제할 수 없습니다.",
                    f"대체 카테고리를 지정하세요. 예: category remove {name} --replace etc",
                )
            if replace_with == name:
                raise ValidationError("대체 카테고리는 삭제할 카테고리와 달라야 합니다.", "다른 카테고리를 지정하세요.")
            self.require(replace_with)
            if tx_in_use:
                self.transactions.rewrite_each(
                    lambda tx: replace(tx, category=replace_with) if tx.category == name else tx
                )
            if rules_in_use and self.recurring:
                self.recurring.rewrite_each(
                    lambda r: replace(r, category=replace_with) if r.category == name else r
                )
        self.categories.remove(name)
        return tx_in_use, rules_in_use


class LedgerService:
    """거래 추가/조회/검색/수정/삭제."""

    def __init__(self, transactions: TransactionRepository, categories: CategoryService) -> None:
        self.transactions = transactions
        self.categories = categories

    def add(
        self,
        date: str,
        tx_type: TxType,
        category: str,
        amount: int,
        memo: str = "",
        tags: tuple[str, ...] = (),
    ) -> Transaction:
        self.categories.require(category)
        tx = Transaction(
            id=self.transactions.next_id(),
            type=tx_type,
            date=date,
            amount=amount,
            category=category,
            memo=memo,
            tags=tags,
        )
        self.transactions.add(tx)
        return tx

    @measure_time
    def latest(self, limit: int) -> list[Transaction]:
        return _newest_first(self.transactions.iter_all(), limit)

    def iter_matching(self, flt: TransactionFilter) -> Iterator[Transaction]:
        """조건에 맞는 거래만 흘려보내는 제너레이터 (파이프라인)."""
        return (tx for tx in self.transactions.iter_all() if flt.matches(tx))

    @measure_time
    def search(self, flt: TransactionFilter, limit: int | None = None) -> list[Transaction]:
        return _newest_first(self.iter_matching(flt), limit)

    def get(self, tx_id: str) -> Transaction:
        tx = self.transactions.get(tx_id)
        if tx is None:
            raise NotFoundError(f"없는 데이터입니다: id={tx_id}", "list 또는 search 로 id 를 확인하세요.")
        return tx

    def update(self, tx_id: str, **changes: Any) -> tuple[Transaction, Transaction]:
        """지정된 필드만 바꾼다. (이전, 이후) 거래를 반환."""
        if not changes:
            raise ValidationError(
                "수정할 항목이 없습니다.",
                "예: update --id TX-000001 --amount 20000 (--date/--type/--category/--amount/--memo/--tags)",
            )
        before = self.get(tx_id)
        if "category" in changes:
            self.categories.require(changes["category"])
        after = replace(before, **changes)
        self.transactions.replace(after)
        return before, after

    def delete(self, tx_id: str) -> Transaction:
        tx = self.get(tx_id)
        self.transactions.delete(tx_id)
        return tx


class BudgetService:
    def __init__(self, budgets: BudgetStore) -> None:
        self.budgets = budgets

    def set(self, month: str, amount: int) -> Budget:
        budget = Budget(month=month, amount=amount)
        self.budgets.set(budget)
        return budget

    def get(self, month: str) -> Budget | None:
        return self.budgets.get(month)

    def list(self) -> list[Budget]:
        return sorted(self.budgets.iter_all(), key=lambda b: b.month)


class ReportService:
    def __init__(self, transactions: TransactionRepository, budgets: BudgetService) -> None:
        self.transactions = transactions
        self.budgets = budgets

    @measure_time
    def monthly_summary(self, month: str, top: int = 3) -> MonthlySummary:
        """한 번의 스트리밍 순회로 수입/지출/카테고리별 합계를 집계한다."""
        summary = MonthlySummary(month=month)
        by_category: defaultdict[str, int] = defaultdict(int)
        for tx in self.transactions.iter_all():
            if tx.month != month:
                continue
            summary.count += 1
            if tx.type == "income":
                summary.income += tx.amount
            else:
                summary.expense += tx.amount
                by_category[tx.category] += tx.amount
        summary.top_expenses = heapq.nlargest(top, by_category.items(), key=lambda kv: (kv[1], kv[0]))
        budget = self.budgets.get(month)
        summary.budget = budget.amount if budget else None
        return summary


class CsvService:
    """CSV 가져오기/내보내기. 스키마: date,type,category,amount,memo,tags (UTF-8, 헤더 포함)"""

    def __init__(self, transactions: TransactionRepository, ledger: LedgerService, categories: CategoryService) -> None:
        self.transactions = transactions
        self.ledger = ledger
        self.categories = categories

    @measure_time
    def import_csv(self, path: Path) -> ImportResult:
        """유효한 행만 일괄 등록한다. 잘못된 행은 건너뛰고 사유를 기록한다."""
        if not path.is_file():
            raise NotFoundError(f"가져올 파일이 없습니다: {path}", "--from 경로를 확인하세요.")
        result = ImportResult()
        valid: list[Transaction] = []
        known = set(self.categories.list())
        next_number = parse_tx_number(self.transactions.next_id())
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                missing = [c for c in CSV_REQUIRED if c not in (reader.fieldnames or [])]
                if missing:
                    raise ValidationError(
                        f"CSV 헤더에 필수 컬럼이 없습니다: {', '.join(missing)}",
                        f"첫 줄은 헤더여야 합니다: {','.join(CSV_COLUMNS)}",
                    )
                for lineno, row in enumerate(reader, start=2):
                    try:
                        tx = self._row_to_tx(row, known, format_tx_id(next_number))
                    except AppError as e:
                        result.skipped += 1
                        result.errors.append(f"{lineno}행: {e.message}")
                        continue
                    valid.append(tx)
                    next_number += 1
        except UnicodeDecodeError:
            raise ValidationError(f"UTF-8 로 읽을 수 없는 파일입니다: {path}", "CSV 를 UTF-8 로 저장한 뒤 다시 시도하세요.") from None
        except csv.Error as e:
            raise ValidationError(f"CSV 형식 오류: {e}", "쉼표/따옴표가 올바른지 확인하세요.") from None
        self.transactions.add_many(valid)
        result.imported = len(valid)
        return result

    @staticmethod
    def _row_to_tx(row: dict[str, str | None], known: set[str], tx_id: str) -> Transaction:
        def col(name: str) -> str:
            return (row.get(name) or "").strip()

        for name in CSV_REQUIRED:
            if not col(name):
                raise ValidationError(f"필수 값 '{name}' 이(가) 비어 있습니다.")
        category = col("category")
        if category not in known:
            raise ValidationError(f"등록되지 않은 카테고리 '{category}'")
        return Transaction(
            id=tx_id,
            date=parse_date(col("date")),
            type=parse_type(col("type")),
            category=category,
            amount=parse_amount(col("amount")),
            memo=parse_memo(col("memo")),
            tags=parse_tags(col("tags")),
        )

    @measure_time
    def export_csv(self, path: Path, flt: TransactionFilter) -> int:
        """조건에 맞는 거래를 날짜순으로 CSV 에 쓴다(원자적 쓰기). 기록한 건수 반환."""
        rows = sorted(self.ledger.iter_matching(flt), key=lambda tx: tx.sort_key)

        def lines() -> Iterator[str]:
            yield _csv_line(CSV_COLUMNS)
            for tx in rows:
                yield _csv_line((tx.date, tx.type, tx.category, str(tx.amount), tx.memo, ",".join(tx.tags)))

        try:
            atomic_write_lines(path, lines())
        except OSError as e:
            raise StorageError(f"CSV 파일을 쓸 수 없습니다: {path} ({e.strerror})", "--out 경로와 쓰기 권한을 확인하세요.") from None
        return len(rows)


def _csv_line(values: tuple[str, ...]) -> str:
    """한 행을 CSV 문자열로 변환 (쉼표/따옴표 이스케이프 포함)."""
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(values)
    return buf.getvalue()


class RecurringService:
    """반복 내역(보너스): 규칙 등록/조회/삭제와 특정 월 자동 생성."""

    def __init__(
        self, store: RecurringStore, transactions: TransactionRepository, categories: CategoryService
    ) -> None:
        self.store = store
        self.transactions = transactions
        self.categories = categories

    def add(
        self,
        tx_type: TxType,
        category: str,
        amount: int,
        day: int,
        memo: str = "",
        tags: tuple[str, ...] = (),
        start: str | None = None,
        end: str | None = None,
    ) -> RecurringRule:
        self.categories.require(category)
        check_month_range(start, end)
        rule = RecurringRule(
            id=self.store.next_id(),
            type=tx_type,
            category=category,
            amount=amount,
            day=day,
            memo=memo,
            tags=tags,
            start=start,
            end=end,
        )
        self.store.add(rule)
        return rule

    def list(self) -> list[RecurringRule]:
        return list(self.store.iter_all())

    def remove(self, rule_id: str) -> RecurringRule:
        rule = self.store.get(rule_id)
        if rule is None:
            raise NotFoundError(f"없는 반복 내역입니다: id={rule_id}", "recurring list 로 id 를 확인하세요.")
        self.store.rewrite_each(lambda r: None if r.id == rule_id else r)
        return rule

    @measure_time
    def apply(self, month: str) -> ApplyResult:
        """month 에 해당하는 규칙으로 거래를 생성한다.

        - 기간(start~end) 밖의 규칙은 대상이 아니다.
        - 이미 그 달에 적용한 규칙은 건너뛴다(중복 생성 방지).
        - 카테고리가 사라진 규칙은 사유와 함께 건너뛴다.
        """
        result = ApplyResult(month=month)
        known = set(self.categories.list())
        next_number = parse_tx_number(self.transactions.next_id())
        applied_ids: set[str] = set()
        for rule in self.store.iter_all():
            if not rule.active_in(month):
                continue
            if month in rule.applied:
                result.skipped.append(f"{rule.id}: 이미 {month} 에 적용되었습니다.")
                continue
            if rule.category not in known:
                result.skipped.append(f"{rule.id}: 등록되지 않은 카테고리 '{rule.category}'")
                continue
            result.created.append(rule.to_transaction(format_tx_id(next_number), month))
            applied_ids.add(rule.id)
            next_number += 1
        if result.created:
            # 거래를 먼저 추가한 뒤 규칙에 적용 월을 기록한다. 두 단계는 각각 원자적이지만,
            # 그 사이에 강제 종료되면 다음 apply 때 같은 달 거래가 한 번 더 생길 수 있다.
            self.transactions.add_many(result.created)
            self.store.rewrite_each(
                lambda r: replace(r, applied=tuple(sorted({*r.applied, month}))) if r.id in applied_ids else r
            )
        return result


class BackupService:
    """데이터 파일을 타임스탬프 폴더로 복사한다 (보너스: 백업)."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def backup(self) -> tuple[Path, list[str]]:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.data_dir / "backups" / stamp
        suffix = 1
        while target.exists():
            target = self.data_dir / "backups" / f"{stamp}-{suffix}"
            suffix += 1
        copied: list[str] = []
        try:
            target.mkdir(parents=True)
            for name in DATA_FILES:
                src = self.data_dir / name
                if src.exists():
                    shutil.copy2(src, target / name)
                    copied.append(name)
        except OSError as e:
            raise StorageError(f"백업에 실패했습니다: {e.strerror}", "디스크 용량과 쓰기 권한을 확인하세요.") from None
        return target, copied
