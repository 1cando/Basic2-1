"""README 8장 보너스 과제 시연용 스크립트. 프로젝트 루트에서 실행: python -m examples.atomic_demo"""

from pathlib import Path

from budget_app.storage import TransactionRepository

data = Path("data")
repo = TransactionRepository(data)
before = (data / "transactions.jsonl").read_text(encoding="utf-8")
print("재작성 전 거래 수:", sum(1 for _ in repo.iter_all()))


def crash_midway(tx):
    if tx.id == "TX-000005":  # 다섯 번째 거래를 쓰는 도중 강제로 오류를 낸다
        raise RuntimeError("쓰기 도중 오류 발생(강제)")
    return tx


try:
    repo.rewrite_each(crash_midway)
except RuntimeError as e:
    print("재작성 실패:", e)

after = (data / "transactions.jsonl").read_text(encoding="utf-8")
print("원본 파일이 그대로인가?", before == after)
print("남은 임시 파일:", [p.name for p in data.glob(".*.tmp")])
print("재작성 후 거래 수:", sum(1 for _ in repo.iter_all()))
