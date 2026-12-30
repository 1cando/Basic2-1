"""CLI 계층: 인자 파싱, 대화형 입력, 화면 출력.

규칙/저장은 서비스 계층에 맡기고, 여기서는 '사용자와의 대화'만 담당한다.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TypeVar

from . import __version__
from .decorators import EXIT_OK, handle_errors, log_execution, logger, print_error
from .errors import AppError, ValidationError
from .formatters import (
    format_recurring_rules,
    format_summary,
    format_transaction_detail,
    format_transactions,
    won,
)
from .models import TransactionFilter
from .services import (
    BackupService,
    BudgetService,
    CategoryService,
    CsvService,
    LedgerService,
    RecurringService,
    ReportService,
)
from .storage import BudgetStore, CategoryStore, RecurringStore, TransactionRepository
from .validators import (
    check_date_range,
    check_month_range,
    parse_amount,
    parse_category_name,
    parse_date,
    parse_day,
    parse_memo,
    parse_month,
    parse_tags,
    parse_type,
)

T = TypeVar("T")
DEFAULT_DATA_DIR = "./data"
DEFAULT_LIST_LIMIT = 20
EXIT_USAGE = 2


# --------------------------------------------------------------------------- #
# 애플리케이션 조립 (의존성 연결)
# --------------------------------------------------------------------------- #
@dataclass
class App:
    data_dir: Path
    ledger: LedgerService
    categories: CategoryService
    budgets: BudgetService
    reports: ReportService
    csv: CsvService
    recurring: RecurringService
    backups: BackupService

    @classmethod
    def open(cls, data_dir: Path) -> "App":
        tx_repo = TransactionRepository(data_dir)
        cat_store = CategoryStore(data_dir)
        budget_store = BudgetStore(data_dir)
        recurring_store = RecurringStore(data_dir)

        created = [s.ensure() for s in (tx_repo, cat_store, budget_store, recurring_store)]
        if all(created):
            print(f"[초기화] 저장 폴더를 만들었습니다: {data_dir}")
        if cat_store.ensure_defaults():
            print(f"[초기화] 기본 카테고리를 생성했습니다: {', '.join(cat_store.names())}")

        categories = CategoryService(cat_store, tx_repo, recurring_store)
        ledger = LedgerService(tx_repo, categories)
        budgets = BudgetService(budget_store)
        return cls(
            data_dir=data_dir,
            ledger=ledger,
            categories=categories,
            budgets=budgets,
            reports=ReportService(tx_repo, budgets),
            csv=CsvService(tx_repo, ledger, categories),
            recurring=RecurringService(recurring_store, tx_repo, categories),
            backups=BackupService(data_dir),
        )


# --------------------------------------------------------------------------- #
# 대화형 입력 도우미
# --------------------------------------------------------------------------- #
def ask(label: str) -> str:
    try:
        return input(label)
    except EOFError:
        print()
        raise AppError("입력이 중단되었습니다 (EOF).", "명령을 다시 실행해 값을 입력하세요.") from None


def ask_until_valid(label: str, parse: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        raw = ask(label)
        try:
            return parse(raw)
        except ValidationError as e:
            print_error(e.message, e.hint)


def optional(parse: Callable[[str], T], empty: T) -> Callable[[str], T]:
    """빈 입력이면 empty 를 돌려주는 파서로 감싼다."""
    return lambda raw: empty if not raw.strip() else parse(raw)


# --------------------------------------------------------------------------- #
# 명령 핸들러 (반환값 = 종료 코드)
# --------------------------------------------------------------------------- #
Handler = Callable[[argparse.Namespace, App], int]


@log_execution
def cmd_add(args: argparse.Namespace, app: App) -> int:
    print("새 거래를 입력하세요. (Ctrl+C 로 취소)")
    date = ask_until_valid("날짜(YYYY-MM-DD): ", parse_date)
    tx_type = ask_until_valid("타입(income/expense): ", parse_type)
    print(f"  등록된 카테고리: {', '.join(app.categories.list())}")
    category = ask_until_valid(
        "카테고리: ", lambda raw: app.categories.require(parse_category_name(raw))
    )
    amount = ask_until_valid("금액(양수): ", parse_amount)
    memo = parse_memo(ask("메모(선택): "))
    tags = parse_tags(ask("태그(쉼표로 구분, 없으면 엔터): "))
    tx = app.ledger.add(date, tx_type, category, amount, memo, tags)
    print(f"[저장 완료] id={tx.id}")
    return EXIT_OK


@log_execution
def cmd_list(args: argparse.Namespace, app: App) -> int:
    txs = app.ledger.latest(args.limit)
    if not txs:
        print("[데이터 없음] 등록된 거래가 없습니다. 'add' 로 거래를 추가하세요.")
        return EXIT_OK
    print(format_transactions(txs))
    print(f"\n최신순 {len(txs)}건 표시 (--limit {args.limit})")
    return EXIT_OK


def _filter_from_args(args: argparse.Namespace) -> TransactionFilter:
    date_from: str | None = getattr(args, "date_from", None)
    date_to: str | None = getattr(args, "date_to", None)
    month: str | None = getattr(args, "month", None)
    if month:
        if date_from or date_to:
            raise ValidationError("--month 와 --from/--to 는 함께 쓸 수 없습니다.", "둘 중 하나만 지정하세요.")
        date_from, date_to = f"{month}-01", f"{month}-31"
    check_date_range(date_from, date_to)
    return TransactionFilter(
        date_from=date_from,
        date_to=date_to,
        category=getattr(args, "category", None),
        type=getattr(args, "type", None),
        keyword=getattr(args, "q", None),
        tag=getattr(args, "tag", None),
    )


@log_execution
def cmd_search(args: argparse.Namespace, app: App) -> int:
    flt = _filter_from_args(args)
    txs = app.ledger.search(flt, args.limit)
    if not txs:
        print("[검색 결과 없음] 조건에 맞는 거래가 없습니다.")
        return EXIT_OK
    print(format_transactions(txs))
    print(f"\n검색 결과 {len(txs)}건 (최신순)")
    return EXIT_OK


@log_execution
def cmd_summary(args: argparse.Namespace, app: App) -> int:
    summary = app.reports.monthly_summary(args.month, args.top)
    print(format_summary(summary, args.top))
    return EXIT_OK


@log_execution
def cmd_budget(args: argparse.Namespace, app: App) -> int:
    if args.action == "set":
        budget = app.budgets.set(args.month, args.amount)
        print(f"[저장 완료] {budget.month} 예산 {won(budget.amount)}")
    elif args.action == "show":
        found = app.budgets.get(args.month)
        if found is None:
            print(f"[데이터 없음] {args.month} 예산이 설정되지 않았습니다.")
        else:
            print(f"{found.month} 예산: {won(found.amount)}")
    else:  # list
        budgets = app.budgets.list()
        if not budgets:
            print("[데이터 없음] 설정된 예산이 없습니다.")
        for b in budgets:
            print(f"- {b.month}: {won(b.amount)}")
    return EXIT_OK


@log_execution
def cmd_category(args: argparse.Namespace, app: App) -> int:
    if args.action == "list":
        for name in app.categories.list():
            print(f"- {name}")
    elif args.action == "add":
        name = parse_category_name(args.name) if args.name else ask_until_valid("카테고리명: ", parse_category_name)
        app.categories.add(name)
        print(f"[저장 완료] category={name}")
    else:  # remove
        name = parse_category_name(args.name) if args.name else ask_until_valid("삭제할 카테고리명: ", parse_category_name)
        moved_tx, moved_rules = app.categories.remove(name, args.replace)
        if moved_tx:
            print(f"[이동 완료] {moved_tx}건의 거래를 '{name}' → '{args.replace}' 로 변경했습니다.")
        if moved_rules:
            print(f"[이동 완료] {moved_rules}건의 반복 내역을 '{name}' → '{args.replace}' 로 변경했습니다.")
        print(f"[삭제 완료] category={name}")
    return EXIT_OK


@log_execution
def cmd_update(args: argparse.Namespace, app: App) -> int:
    changes: dict[str, object] = {}
    if args.date is not None:
        changes["date"] = args.date
    if args.type is not None:
        changes["type"] = args.type
    if args.category is not None:
        changes["category"] = args.category
    if args.amount is not None:
        changes["amount"] = args.amount
    if args.memo is not None:
        changes["memo"] = parse_memo(args.memo)
    if args.tags is not None:
        changes["tags"] = parse_tags(args.tags)
    before, after = app.ledger.update(args.id, **changes)
    print(f"[수정 완료] id={after.id}")
    print(f"  이전: {format_transaction_detail(before)}")
    print(f"  이후: {format_transaction_detail(after)}")
    return EXIT_OK


@log_execution
def cmd_delete(args: argparse.Namespace, app: App) -> int:
    tx = app.ledger.delete(args.id)
    print(f"[삭제 완료] {format_transaction_detail(tx)}")
    return EXIT_OK


@log_execution
def cmd_import(args: argparse.Namespace, app: App) -> int:
    result = app.csv.import_csv(Path(args.source))
    for err in result.errors:
        print(f"  [건너뜀] {err}", file=sys.stderr)
    print(f"[완료] imported={result.imported}, skipped={result.skipped}")
    if result.skipped:
        print("[힌트] 건너뛴 행은 위 사유를 고친 뒤 다시 import 하세요.", file=sys.stderr)
    return EXIT_OK


@log_execution
def cmd_export(args: argparse.Namespace, app: App) -> int:
    if not (args.month or args.date_from or args.date_to):
        raise ValidationError(
            "export 에는 기간 조건이 필요합니다.",
            "--month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD 를 지정하세요.",
        )
    out = Path(args.out)
    count = app.csv.export_csv(out, _filter_from_args(args))
    print(f"[완료] {out} ({count} records)")
    return EXIT_OK


@log_execution
def cmd_recurring(args: argparse.Namespace, app: App) -> int:
    if args.action == "add":
        print("반복 내역을 입력하세요. (Ctrl+C 로 취소)")
        tx_type = ask_until_valid("타입(income/expense): ", parse_type)
        print(f"  등록된 카테고리: {', '.join(app.categories.list())}")
        category = ask_until_valid(
            "카테고리: ", lambda raw: app.categories.require(parse_category_name(raw))
        )
        amount = ask_until_valid("금액(양수): ", parse_amount)
        day = ask_until_valid("매월 며칠(1-31, 짧은 달은 말일): ", parse_day)
        memo = parse_memo(ask("메모(선택): "))
        tags = parse_tags(ask("태그(쉼표로 구분, 없으면 엔터): "))
        start = ask_until_valid("시작 월(YYYY-MM, 없으면 엔터): ", optional(parse_month, None))

        def parse_end(raw: str) -> str | None:
            end = optional(parse_month, None)(raw)
            check_month_range(start, end)
            return end

        end = ask_until_valid("종료 월(YYYY-MM, 없으면 엔터): ", parse_end)
        rule = app.recurring.add(tx_type, category, amount, day, memo, tags, start, end)
        print(f"[저장 완료] id={rule.id} (매월 {rule.day}일 {rule.type} {rule.category} {won(rule.amount)})")
    elif args.action == "list":
        rules = app.recurring.list()
        if not rules:
            print("[데이터 없음] 등록된 반복 내역이 없습니다. 'recurring add' 로 등록하세요.")
        else:
            print(format_recurring_rules(rules))
    elif args.action == "remove":
        rule = app.recurring.remove(args.id)
        print(f"[삭제 완료] id={rule.id} (매월 {rule.day}일 {rule.category} {won(rule.amount)})")
    else:  # apply
        result = app.recurring.apply(args.month)
        if result.created:
            print(format_transactions(result.created))
        for reason in result.skipped:
            print(f"  [건너뜀] {reason}")
        print(f"[완료] {result.month} 반복 내역 적용: created={len(result.created)}, skipped={len(result.skipped)}")
        if not result.created and not result.skipped:
            print(f"[힌트] {result.month} 에 해당하는 반복 내역이 없습니다. 'recurring list' 로 기간을 확인하세요.")
    return EXIT_OK


@log_execution
def cmd_backup(args: argparse.Namespace, app: App) -> int:
    target, copied = app.backups.backup()
    print(f"[백업 완료] {target} ({', '.join(copied)})")
    return EXIT_OK


# --------------------------------------------------------------------------- #
# 인자 파서
# --------------------------------------------------------------------------- #
class KoreanArgumentParser(argparse.ArgumentParser):
    """argparse 오류도 '[오류]/[힌트]' 형식으로 출력한다."""

    def error(self, message: str) -> NoReturn:
        print_error(f"잘못된 명령/옵션입니다: {message}", f"'{self.prog} --help' 로 사용법을 확인하세요.")
        sys.exit(EXIT_USAGE)


def _arg(parse: Callable[[str], T]) -> Callable[[str], T]:
    """검증 함수를 argparse type 으로 쓰기 위한 어댑터."""

    def convert(value: str) -> T:
        try:
            return parse(value)
        except ValidationError as e:
            raise argparse.ArgumentTypeError(f"{e.message} ({e.hint})" if e.hint else e.message) from None

    convert.__name__ = parse.__name__.replace("parse_", "")
    return convert


def _positive_int(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"정수가 아닙니다: '{value}'") from None
    if n <= 0:
        raise argparse.ArgumentTypeError(f"1 이상이어야 합니다: {n}")
    return n


def _add_filter_options(p: argparse.ArgumentParser, *, with_month: bool = False) -> None:
    if with_month:
        p.add_argument("--month", type=_arg(parse_month), help="대상 월 (YYYY-MM)")
    p.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD", type=_arg(parse_date), help="시작일(포함)")
    p.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD", type=_arg(parse_date), help="종료일(포함)")
    p.add_argument("--category", type=_arg(parse_category_name), help="카테고리")
    p.add_argument("--type", type=_arg(parse_type), choices=("income", "expense"), help="income / expense")
    p.add_argument("--q", metavar="KEYWORD", help="메모 키워드(부분 일치, 대소문자 무시)")
    p.add_argument("--tag", help="태그(정확히 일치)")


def build_parser() -> argparse.ArgumentParser:
    # 모든 하위 명령에서 --data-dir/--verbose 를 쓸 수 있게 공통 부모 파서를 둔다.
    common = KoreanArgumentParser(add_help=False)
    common.add_argument("--data-dir", default=argparse.SUPPRESS, help=f"저장 폴더 (기본: {DEFAULT_DATA_DIR})")
    common.add_argument("--verbose", action="store_true", default=argparse.SUPPRESS, help="실행 로그/시간을 화면에도 출력")

    parser = KoreanArgumentParser(
        prog="python -m budget_app",
        description="파일 기반 콘솔 가계부",
        epilog="각 명령의 사용법: python -m budget_app <command> --help",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help=f"저장 폴더 (기본: {DEFAULT_DATA_DIR})")
    parser.add_argument("--verbose", action="store_true", help="실행 로그/시간을 화면에도 출력")
    sub = parser.add_subparsers(dest="command", metavar="<command>", parser_class=KoreanArgumentParser)

    def command(name: str, handler: Handler, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, parents=[common], help=help_text, description=help_text)
        p.set_defaults(handler=handler)
        return p

    command("add", cmd_add, "거래 추가 (대화형 입력)")

    p = command("list", cmd_list, "거래 목록 (최신순)")
    p.add_argument("--limit", type=_positive_int, default=DEFAULT_LIST_LIMIT, help=f"표시 개수 (기본: {DEFAULT_LIST_LIMIT})")

    p = command("search", cmd_search, "조건 검색 (최신순)")
    _add_filter_options(p)
    p.add_argument("--limit", type=_positive_int, default=None, help="최대 표시 개수 (기본: 전체)")

    p = command("summary", cmd_summary, "월별 요약 + 예산 사용률")
    p.add_argument("--month", required=True, type=_arg(parse_month), help="대상 월 (YYYY-MM)")
    p.add_argument("--top", type=_positive_int, default=3, help="카테고리별 지출 TOP N (기본: 3)")

    p = command("budget", cmd_budget, "월 예산 설정/조회")
    bsub = p.add_subparsers(dest="action", metavar="<action>", required=True, parser_class=KoreanArgumentParser)
    bp = bsub.add_parser("set", parents=[common], help="예산 설정(같은 달은 덮어씀)", description="예산 설정")
    bp.add_argument("--month", required=True, type=_arg(parse_month), help="YYYY-MM")
    bp.add_argument("--amount", required=True, type=_arg(parse_amount), help="예산 금액(양수)")
    bp = bsub.add_parser("show", parents=[common], help="특정 월 예산 조회", description="특정 월 예산 조회")
    bp.add_argument("--month", required=True, type=_arg(parse_month), help="YYYY-MM")
    bsub.add_parser("list", parents=[common], help="전체 예산 목록", description="전체 예산 목록")

    p = command("category", cmd_category, "카테고리 관리 (add/list/remove)")
    csub = p.add_subparsers(dest="action", metavar="<action>", required=True, parser_class=KoreanArgumentParser)
    cp = csub.add_parser("add", parents=[common], help="카테고리 추가 (이름 생략 시 대화형)", description="카테고리 추가")
    cp.add_argument("name", nargs="?", help="카테고리명")
    csub.add_parser("list", parents=[common], help="카테고리 목록", description="카테고리 목록")
    cp = csub.add_parser(
        "remove", parents=[common], help="카테고리 삭제 (사용 중이면 --replace 필요)", description="카테고리 삭제"
    )
    cp.add_argument("name", nargs="?", help="삭제할 카테고리명")
    cp.add_argument("--replace", metavar="CATEGORY", type=_arg(parse_category_name), help="사용 중인 거래를 옮길 대체 카테고리")

    p = command("update", cmd_update, "거래 수정 (옵션 방식, 지정한 항목만 변경)")
    p.add_argument("--id", required=True, help="수정할 거래 id (예: TX-000001)")
    p.add_argument("--date", type=_arg(parse_date), help="YYYY-MM-DD")
    p.add_argument("--type", type=_arg(parse_type), help="income / expense")
    p.add_argument("--category", type=_arg(parse_category_name), help="등록된 카테고리")
    p.add_argument("--amount", type=_arg(parse_amount), help="양수 금액")
    p.add_argument("--memo", help="메모 (빈 문자열 \"\" 이면 지움)")
    p.add_argument("--tags", help="쉼표 구분 태그 (빈 문자열 \"\" 이면 지움)")

    p = command("delete", cmd_delete, "거래 삭제")
    p.add_argument("--id", required=True, help="삭제할 거래 id")

    p = command("import", cmd_import, "CSV 가져오기")
    p.add_argument("--from", dest="source", required=True, metavar="CSV", help="가져올 CSV 경로")

    p = command("export", cmd_export, "CSV 내보내기 (--month 또는 --from/--to 필수)")
    p.add_argument("--out", required=True, metavar="CSV", help="저장할 CSV 경로")
    _add_filter_options(p, with_month=True)

    p = command("recurring", cmd_recurring, "반복 내역 관리/자동 생성 (add/list/remove/apply)")
    rsub = p.add_subparsers(dest="action", metavar="<action>", required=True, parser_class=KoreanArgumentParser)
    rsub.add_parser("add", parents=[common], help="반복 내역 등록 (대화형)", description="반복 내역 등록 (대화형)")
    rsub.add_parser("list", parents=[common], help="반복 내역 목록", description="반복 내역 목록")
    rp = rsub.add_parser("remove", parents=[common], help="반복 내역 삭제", description="반복 내역 삭제")
    rp.add_argument("--id", required=True, help="삭제할 반복 내역 id (예: RC-0001)")
    rp = rsub.add_parser(
        "apply", parents=[common], help="지정한 월의 거래 자동 생성 (같은 달 중복 생성 안 함)",
        description="지정한 월의 거래 자동 생성",
    )
    rp.add_argument("--month", required=True, type=_arg(parse_month), help="생성할 월 (YYYY-MM)")

    command("backup", cmd_backup, "데이터 파일 백업 (data/backups/<타임스탬프>/)")
    return parser


# --------------------------------------------------------------------------- #
# 진입점
# --------------------------------------------------------------------------- #
def _setup_logging(data_dir: Path, verbose: bool) -> None:
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    logger.propagate = False
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(data_dir / "app.log", encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(file_handler)
    except OSError:
        pass  # 로그를 못 남겨도 본 기능은 계속 동작한다
    if verbose:
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.DEBUG)
        console.setFormatter(logging.Formatter("[log] %(message)s"))
        logger.addHandler(console)


@handle_errors
def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "handler", None):
        parser.print_help()
        return EXIT_USAGE
    data_dir = Path(args.data_dir).expanduser()
    if data_dir.exists() and not data_dir.is_dir():
        raise AppError(f"저장 경로가 폴더가 아닙니다: {data_dir}", "--data-dir 에 폴더 경로를 지정하세요.")
    _setup_logging(data_dir, args.verbose)
    logger.info("command: %s", " ".join(sys.argv[1:] if argv is None else argv))
    app = App.open(data_dir)
    handler: Handler = args.handler
    return handler(args, app)
