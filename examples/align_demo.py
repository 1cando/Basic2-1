"""README 8장 보너스 과제 시연용 스크립트. 프로젝트 루트에서 실행: python -m examples.align_demo"""

from budget_app.formatters import format_table

headers = ("ID", "카테고리", "메모")
rows = [("TX-000001", "food", "점심 김밥"), ("TX-000005", "food", "저녁 김치찌개"), ("TX-000006", "cafe", "latte")]

print("[1] str.ljust 로 맞춘 경우 (글자 수 기준)")
widths = [max(len(r[i]) for r in (headers, *rows)) for i in range(len(headers))]
for r in (headers, *rows):
    print(" | ".join(c.ljust(widths[i]) for i, c in enumerate(r)))

print()
print("[2] formatters.format_table 로 맞춘 경우 (화면 폭 기준)")
print(format_table(headers, rows))
