"""표준 라이브러리 unittest 만 사용한 테스트.

실행: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from budget_app.cli import main
from budget_app.errors import NotFoundError, ValidationError
from budget_app.models import TransactionFilter
from budget_app.storage import TRANSACTIONS_FILE, TransactionRepository
from budget_app.validators import parse_amount, parse_date, parse_month, parse_tags, parse_type


def run(data_dir: Path, *argv: str, stdin: str = "") -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    inputs = iter(stdin.splitlines())

    def fake_input(prompt: str = "") -> str:
        out.write(prompt)
        try:
            return next(inputs)
        except StopIteration:
            raise EOFError from None

    with mock.patch("builtins.input", fake_input), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(["--data-dir", str(data_dir), *argv])
        except SystemExit as e:  # argparse --help / 사용법 오류
            code = int(e.code or 0)
    return code, out.getvalue(), err.getvalue()


def add_tx(data_dir: Path, date: str, tx_type: str, category: str, amount: int, memo: str = "", tags: str = "") -> str:
    code, out, _ = run(data_dir, "add", stdin=f"{date}\n{tx_type}\n{category}\n{amount}\n{memo}\n{tags}\n")
    assert code == 0, out
    return out.strip().rsplit("id=", 1)[1]


class ValidatorTest(unittest.TestCase):
    def test_date(self) -> None:
        self.assertEqual(parse_date(" 2024-01-15 "), "2024-01-15")
        for bad in ("2024-13-40", "2024-02-30", "2024-1-5", "abc", ""):
            with self.assertRaises(ValidationError):
                parse_date(bad)

    def test_month(self) -> None:
        self.assertEqual(parse_month("2024-01"), "2024-01")
        with self.assertRaises(ValidationError):
            parse_month("2024-13")

    def test_amount(self) -> None:
        self.assertEqual(parse_amount("15,000"), 15000)
        for bad in ("0", "-1", "1.5", "abc"):
            with self.assertRaises(ValidationError):
                parse_amount(bad)

    def test_type_and_tags(self) -> None:
        self.assertEqual(parse_type("EXPENSE"), "expense")
        with self.assertRaises(ValidationError):
            parse_type("spend")
        self.assertEqual(parse_tags(" a, b,,a "), ("a", "b"))


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name) / "data"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_sample_csv_imports_cleanly(self) -> None:
        sample = Path(__file__).resolve().parent.parent / "examples" / "sample.csv"
        code, out, _ = run(self.data, "import", "--from", str(sample))
        self.assertEqual(code, 0)
        self.assertIn("imported=10, skipped=0", out)

    def test_first_run_creates_three_files_and_default_categories(self) -> None:
        code, out, _ = run(self.data, "category", "list")
        self.assertEqual(code, 0)
        self.assertIn("[초기화]", out)
        for name in ("transactions.jsonl", "categories.jsonl", "budgets.jsonl"):
            self.assertTrue((self.data / name).exists(), name)
        self.assertIn("- food", out)

    def test_add_reprompts_on_invalid_input(self) -> None:
        stdin = "2024-13-40\n2024-01-15\nbad\nexpense\nunknown\nfood\n0\n15000\n점심\nmeal\n"
        code, out, err = run(self.data, "add", stdin=stdin)
        self.assertEqual(code, 0)
        self.assertIn("[저장 완료] id=TX-000001", out)
        self.assertEqual(err.count("[오류]"), 4)
        self.assertIn("[힌트]", err)

    def test_list_is_newest_first_with_limit(self) -> None:
        add_tx(self.data, "2024-01-10", "expense", "food", 1000)
        add_tx(self.data, "2024-01-20", "expense", "food", 2000)
        add_tx(self.data, "2024-01-15", "income", "salary", 3000)
        code, out, _ = run(self.data, "list", "--limit", "2")
        self.assertEqual(code, 0)
        rows = [line for line in out.splitlines() if line.startswith("TX-")]
        self.assertEqual([r.split(" | ")[0] for r in rows], ["TX-000002", "TX-000003"])

    def test_search_filters(self) -> None:
        add_tx(self.data, "2024-01-10", "expense", "food", 1000, "점심 김밥", "meal")
        add_tx(self.data, "2024-02-10", "expense", "transport", 2000, "버스")
        add_tx(self.data, "2024-02-11", "income", "salary", 3000)
        _, out, _ = run(self.data, "search", "--q", "김밥")
        self.assertIn("TX-000001", out)
        self.assertNotIn("TX-000002", out)
        _, out, _ = run(self.data, "search", "--from", "2024-02-01", "--to", "2024-02-28", "--type", "expense")
        self.assertIn("TX-000002", out)
        self.assertNotIn("TX-000003", out)
        _, out, _ = run(self.data, "search", "--tag", "meal", "--category", "food")
        self.assertIn("TX-000001", out)

    def test_summary_with_budget_warning(self) -> None:
        add_tx(self.data, "2024-01-01", "income", "salary", 1_000_000)
        add_tx(self.data, "2024-01-02", "expense", "rent", 400_000)
        add_tx(self.data, "2024-01-03", "expense", "food", 150_000)
        add_tx(self.data, "2024-02-03", "expense", "food", 999)
        self.assertEqual(run(self.data, "budget", "set", "--month", "2024-01", "--amount", "500000")[0], 0)
        code, out, _ = run(self.data, "summary", "--month", "2024-01", "--top", "1")
        self.assertEqual(code, 0)
        self.assertIn("1,000,000원", out)
        self.assertIn("550,000원", out)
        self.assertIn("450,000원", out)
        self.assertIn("사용률 110.0%", out)
        self.assertIn("[경고]", out)
        self.assertIn("1) rent", out)
        self.assertNotIn("2) food", out)

    def test_summary_empty_month(self) -> None:
        code, out, _ = run(self.data, "summary", "--month", "2030-01")
        self.assertEqual(code, 0)
        self.assertIn("데이터 없음", out)

    def test_update_and_delete(self) -> None:
        tx_id = add_tx(self.data, "2024-01-10", "expense", "food", 1000, "a")
        code, out, _ = run(self.data, "update", "--id", tx_id, "--amount", "5000", "--memo", "")
        self.assertEqual(code, 0)
        record = json.loads((self.data / TRANSACTIONS_FILE).read_text(encoding="utf-8"))
        self.assertEqual((record["amount"], record["memo"]), (5000, ""))

        code, _, err = run(self.data, "update", "--id", "TX-999999", "--amount", "1")
        self.assertNotEqual(code, 0)
        self.assertIn("없는 데이터", err)

        self.assertEqual(run(self.data, "delete", "--id", tx_id)[0], 0)
        code, _, err = run(self.data, "delete", "--id", tx_id)
        self.assertNotEqual(code, 0)
        self.assertIn("없는 데이터", err)

    def test_category_remove_in_use_requires_replacement(self) -> None:
        add_tx(self.data, "2024-01-10", "expense", "food", 1000)
        code, _, err = run(self.data, "category", "remove", "food")
        self.assertNotEqual(code, 0)
        self.assertIn("--replace", err)
        code, out, _ = run(self.data, "category", "remove", "food", "--replace", "etc")
        self.assertEqual(code, 0)
        _, out, _ = run(self.data, "search", "--category", "etc")
        self.assertIn("TX-000001", out)
        _, out, _ = run(self.data, "category", "list")
        self.assertNotIn("- food", out)

    def test_category_add_interactive_and_duplicate(self) -> None:
        code, out, _ = run(self.data, "category", "add", stdin="cafe\n")
        self.assertEqual(code, 0)
        self.assertIn("category=cafe", out)
        code, _, err = run(self.data, "category", "add", "cafe")
        self.assertNotEqual(code, 0)
        self.assertIn("이미 존재", err)

    def test_export_import_roundtrip(self) -> None:
        add_tx(self.data, "2024-01-10", "expense", "food", 1000, "라떼, 샷", "a,b")
        add_tx(self.data, "2024-02-10", "expense", "food", 2000)
        csv_path = self.data.parent / "out.csv"

        code, _, err = run(self.data, "export", "--out", str(csv_path))
        self.assertNotEqual(code, 0)
        self.assertIn("기간 조건", err)

        code, out, _ = run(self.data, "export", "--out", str(csv_path), "--month", "2024-01")
        self.assertEqual(code, 0)
        self.assertIn("(1 records)", out)
        lines = csv_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "date,type,category,amount,memo,tags")
        self.assertEqual(lines[1], '2024-01-10,expense,food,1000,"라떼, 샷","a,b"')

        other = Path(self._tmp.name) / "other"
        code, out, _ = run(other, "import", "--from", str(csv_path))
        self.assertEqual(code, 0)
        self.assertIn("imported=1, skipped=0", out)
        _, out, _ = run(other, "search", "--tag", "b")
        self.assertIn("라떼, 샷", out)

    def test_import_skips_invalid_rows(self) -> None:
        csv_path = Path(self._tmp.name) / "in.csv"
        csv_path.write_text(
            "date,type,category,amount,memo,tags\n"
            "2024-01-01,expense,food,100,,\n"
            "2024-02-30,expense,food,100,,\n"
            "2024-01-01,expense,nope,100,,\n"
            "2024-01-01,spend,food,100,,\n"
            "2024-01-01,expense,food,-1,,\n",
            encoding="utf-8",
        )
        code, out, err = run(self.data, "import", "--from", str(csv_path))
        self.assertEqual(code, 0)
        self.assertIn("imported=1, skipped=4", out)
        self.assertEqual(err.count("[건너뜀]"), 4)

    def test_errors_have_no_traceback_and_nonzero_exit(self) -> None:
        code, _, err = run(self.data, "summary", "--month", "2024-13")
        self.assertNotEqual(code, 0)
        self.assertIn("[오류]", err)
        self.assertNotIn("Traceback", err)
        code, _, err = run(self.data, "import", "--from", "nope.csv")
        self.assertNotEqual(code, 0)
        self.assertIn("[힌트]", err)

    def test_help_exits_zero(self) -> None:
        for argv in (["--help"], ["add", "--help"], ["budget", "set", "--help"]):
            code, out, _ = run(self.data, *argv)
            self.assertEqual(code, 0, argv)
            self.assertIn("usage:", out)

    def test_backup(self) -> None:
        add_tx(self.data, "2024-01-10", "expense", "food", 1000)
        code, out, _ = run(self.data, "backup")
        self.assertEqual(code, 0)
        backups = list((self.data / "backups").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertTrue((backups[0] / TRANSACTIONS_FILE).exists())


class RecurringTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name) / "data"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def add_rule(self, answers: str) -> tuple[int, str, str]:
        return run(self.data, "recurring", "add", stdin=answers)

    def test_add_validates_and_list(self) -> None:
        # 일(day) 40 → 재입력, 시작 > 종료 → 재입력
        code, out, err = self.add_rule("expense\nrent\n500000\n40\n31\n월세\nfixed\n2024-03\n2024-01\n2024-06\n")
        self.assertEqual(code, 0, err)
        self.assertIn("[저장 완료] id=RC-0001", out)
        self.assertEqual(err.count("[오류]"), 2)
        _, out, _ = run(self.data, "recurring", "list")
        self.assertIn("2024-03 ~ 2024-06", out)
        self.assertTrue((self.data / "recurring.jsonl").exists())

    def test_apply_creates_once_per_month_and_clamps_day(self) -> None:
        self.add_rule("income\nsalary\n3000000\n25\n월급\n\n\n\n")
        self.add_rule("expense\nrent\n500000\n31\n월세\nfixed\n2024-01\n2024-03\n")
        code, out, _ = run(self.data, "recurring", "apply", "--month", "2024-02")
        self.assertEqual(code, 0)
        self.assertIn("created=2, skipped=0", out)
        self.assertIn("2024-02-29", out)  # 31일 → 윤년 2월 말일
        self.assertIn("2024-02-25", out)

        code, out, _ = run(self.data, "recurring", "apply", "--month", "2024-02")
        self.assertIn("created=0, skipped=2", out)  # 같은 달 중복 생성 방지

        _, out, _ = run(self.data, "recurring", "apply", "--month", "2024-04")
        self.assertIn("created=1, skipped=0", out)  # 월세는 2024-03 까지

        _, out, _ = run(self.data, "summary", "--month", "2024-02")
        self.assertIn("3,000,000원", out)
        self.assertIn("500,000원", out)

    def test_category_in_use_by_rule_and_remove(self) -> None:
        self.add_rule("expense\nrent\n500000\n5\n\n\n\n\n")
        code, _, err = run(self.data, "category", "remove", "rent")
        self.assertNotEqual(code, 0)
        self.assertIn("반복 내역 1건", err)
        code, out, _ = run(self.data, "category", "remove", "rent", "--replace", "etc")
        self.assertEqual(code, 0)
        _, out, _ = run(self.data, "recurring", "list")
        self.assertIn("etc", out)

        code, _, err = run(self.data, "recurring", "remove", "--id", "RC-0099")
        self.assertEqual(code, 3)
        self.assertEqual(run(self.data, "recurring", "remove", "--id", "RC-0001")[0], 0)
        _, out, _ = run(self.data, "recurring", "list")
        self.assertIn("데이터 없음", out)


class PersistenceTest(unittest.TestCase):
    """프로그램을 별도 프로세스로 여러 번 실행해도 데이터가 유지되는지 확인한다."""

    def test_data_survives_restart(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as tmp:
            data = str(Path(tmp) / "data")

            def cli(*args: str, stdin: str = "") -> str:
                proc = subprocess.run(
                    [sys.executable, "-m", "budget_app", "--data-dir", data, *args],
                    input=stdin, capture_output=True, text=True, cwd=repo_root, check=True,
                )
                return proc.stdout

            cli("add", stdin="2024-01-15\nexpense\nfood\n15000\n점심\nmeal\n")
            cli("category", "add", "cafe")
            cli("budget", "set", "--month", "2024-01", "--amount", "500000")
            # 새 프로세스(= 재실행)에서 다시 읽는다
            self.assertIn("TX-000001", cli("list"))
            self.assertIn("- cafe", cli("category", "list"))
            self.assertIn("500,000원", cli("budget", "show", "--month", "2024-01"))
            self.assertIn("사용률 3.0%", cli("summary", "--month", "2024-01"))


class RepositoryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_iter_all_is_a_generator_and_skips_corrupt_lines(self) -> None:
        path = self.data / TRANSACTIONS_FILE
        good = {"id": "TX-000001", "type": "expense", "date": "2024-01-01", "amount": 1, "category": "food"}
        path.write_text(json.dumps(good) + "\n{broken\n\n", encoding="utf-8")
        repo = TransactionRepository(self.data)
        stream = repo.iter_all()
        self.assertTrue(hasattr(stream, "__next__"))  # 리스트가 아닌 이터레이터
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual([tx.id for tx in stream], ["TX-000001"])
        self.assertIn("손상", err.getvalue())

    def test_failed_rewrite_keeps_original_file(self) -> None:
        path = self.data / TRANSACTIONS_FILE
        good = {"id": "TX-000001", "type": "expense", "date": "2024-01-01", "amount": 1, "category": "food"}
        original = json.dumps(good) + "\n"
        path.write_text(original, encoding="utf-8")
        repo = TransactionRepository(self.data)

        def boom(_tx: object) -> None:
            raise RuntimeError("crash in the middle of rewrite")

        with self.assertRaises(RuntimeError):
            repo.rewrite_each(boom)  # type: ignore[arg-type]
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertEqual([p.name for p in self.data.iterdir()], [TRANSACTIONS_FILE])  # 임시 파일 정리됨

    def test_filter_matches(self) -> None:
        from budget_app.models import Transaction

        tx = Transaction("TX-000001", "expense", "2024-01-15", 100, "food", "Lunch", ("meal",))
        self.assertTrue(TransactionFilter(date_from="2024-01-15", date_to="2024-01-15", keyword="lun").matches(tx))
        self.assertFalse(TransactionFilter(tag="other").matches(tx))


class ServiceErrorTest(unittest.TestCase):
    def test_not_found_error_exit_code(self) -> None:
        self.assertEqual(NotFoundError("x").exit_code, 3)


if __name__ == "__main__":
    unittest.main()
