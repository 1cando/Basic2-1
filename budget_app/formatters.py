"""출력 포맷터 (보너스: 외부 라이브러리 없는 테이블 정렬).

한글처럼 화면에서 두 칸을 차지하는 문자를 고려해 열을 맞춘다.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence

from .models import MonthlySummary, RecurringRule, Transaction


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def truncate(text: str, width: int) -> str:
    if display_width(text) <= width:
        return text
    out, used = "", 0
    for ch in text:
        w = display_width(ch)
        if used + w > width - 1:
            break
        out += ch
        used += w
    return out + "…"


def pad(text: str, width: int, align: str = "<") -> str:
    gap = max(width - display_width(text), 0)
    return " " * gap + text if align == ">" else text + " " * gap


def format_table(headers: Sequence[str], rows: Sequence[Sequence[str]], aligns: str = "") -> str:
    aligns = aligns.ljust(len(headers), "<")
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], display_width(cell))

    def line(cells: Sequence[str]) -> str:
        return " | ".join(pad(c, widths[i], aligns[i]) for i, c in enumerate(cells)).rstrip()

    sep = "-+-".join("-" * w for w in widths)
    return "\n".join([line(headers), sep, *(line(r) for r in rows)])


def won(amount: int) -> str:
    return f"{amount:,}원"


def format_transactions(txs: Sequence[Transaction]) -> str:
    headers = ("ID", "날짜", "타입", "카테고리", "금액", "메모", "태그")
    rows = [
        (tx.id, tx.date, tx.type, tx.category, f"{tx.amount:,}", truncate(tx.memo, 24), ",".join(tx.tags))
        for tx in txs
    ]
    return format_table(headers, rows, aligns="<<<<><<")


def format_recurring_rules(rules: Sequence[RecurringRule]) -> str:
    headers = ("ID", "타입", "카테고리", "금액", "매월", "기간", "메모", "적용된 달")
    rows = []
    for r in rules:
        period = f"{r.start or '처음'} ~ {r.end or '계속'}"
        applied = ", ".join(r.applied[-3:]) + (" …" if len(r.applied) > 3 else "")
        rows.append((r.id, r.type, r.category, f"{r.amount:,}", f"{r.day}일", period, truncate(r.memo, 16), applied or "-"))
    return format_table(headers, rows, aligns="<<<>><<<")


def format_transaction_detail(tx: Transaction) -> str:
    return (
        f"{tx.id} | {tx.date} | {tx.type} | {tx.category} | {tx.amount:,} | "
        f"{tx.memo or '-'} | {','.join(tx.tags) or '-'}"
    )


def format_summary(s: MonthlySummary, top: int) -> str:
    lines = [f"=== {s.month} 월별 요약 ==="]
    if not s.has_data:
        lines.append(f"[데이터 없음] {s.month} 에 등록된 거래가 없습니다.")
        if s.budget is not None:
            lines.append(f"예산: {won(s.budget)} (사용률 0.0%)")
        return "\n".join(lines)

    label_rows = [("총 수입", won(s.income)), ("총 지출", won(s.expense)), ("잔액", won(s.balance))]
    lw = max(display_width(k) for k, _ in label_rows)
    vw = max(display_width(v) for _, v in label_rows)
    lines += [f"{pad(k, lw)} : {pad(v, vw, '>')}" for k, v in label_rows]

    if s.budget is not None:
        rate = s.usage_rate or 0.0
        lines.append(f"예산: {won(s.budget)} (사용률 {rate:.1f}%)")
        if s.over_budget:
            lines.append(f"[경고] 예산을 {won(s.expense - s.budget)} 초과했습니다!")
        elif rate >= 80:
            lines.append(f"[주의] 예산의 {rate:.1f}%를 사용했습니다. 남은 예산 {won(s.budget - s.expense)}")
    else:
        lines.append("예산: 미설정 (budget set --month YYYY-MM --amount 금액)")

    lines.append("")
    lines.append(f"지출 TOP {top}")
    if not s.top_expenses:
        lines.append("  (지출 내역 없음)")
    else:
        nw = max(display_width(c) for c, _ in s.top_expenses)
        aw = max(display_width(won(a)) for _, a in s.top_expenses)
        for rank, (cat, amount) in enumerate(s.top_expenses, start=1):
            share = amount / s.expense * 100 if s.expense else 0
            lines.append(f"{rank}) {pad(cat, nw)}  {pad(won(amount), aw, '>')}  ({share:.1f}%)")
    return "\n".join(lines)
