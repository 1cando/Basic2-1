# 콘솔 가계부 (budget_app)

파일 입출력 기반의 **콘솔 가계부**입니다. 수입/지출 기록, 수정/삭제, 검색, 월별 요약, 카테고리 관리, 예산 초과 경고, CSV 가져오기/내보내기, 백업을 지원합니다.
표준 라이브러리만 사용하며(Python 3.10+), 제너레이터 스트리밍 · 데코레이터 · 타입 힌트 · 계층 분리로 "예외 상황에서도 데이터가 안전한 작은 서비스"를 목표로 설계했습니다.

---

## 0. 과제 정리

### 미션
> '작은 서비스'란 기능이 많은 것이 아니라 **예외 상황에서도 데이터가 안전한 것**이다.

Python 으로 파일 입출력 기반 가계부 콘솔 프로그램을 만든다. 데이터는 프로그램 종료 후에도 유지되도록 JSONL 또는 CSV 로 영구 저장하고,
저장 파일은 **제너레이터로 스트리밍** 처리하며, 공통 기능은 **데코레이터**로 분리하고, **타입 힌트**로 계약을 명확히 하며, **모듈 분리**로 유지보수 가능한 구조를 만든다.

### 최종 결과물 — 기능별 입력/요청 · 출력/화면

다음 9가지 기능이 모두 동작합니다. 명령 앞에는 `python -m budget_app` 을 붙여 실행합니다.

| # | 기능 | 입력/요청 | 출력/화면 |
| --- | --- | --- | --- |
| 1 | 거래 추가 `add` | `add` 실행 후 **대화형 입력**: 날짜(YYYY-MM-DD) → 타입(income/expense) → 카테고리(등록된 목록 안내) → 금액(양수) → 메모(선택) → 태그(쉼표 구분, 선택) | `[저장 완료] id=TX-000001`<br>잘못된 값은 `[오류]` + `[힌트]` 를 보여 주고 같은 항목을 다시 묻습니다. |
| 2 | 거래 목록 `list` | `list [--limit N]` (기본 20) | 최신순(날짜 → 등록 순서) 거래 표: `ID \| 날짜 \| 타입 \| 카테고리 \| 금액 \| 메모 \| 태그` + `최신순 N건 표시`<br>파일은 제너레이터로 한 줄씩 읽고 상위 N건만 메모리에 둡니다(스트리밍). 거래가 없으면 `[데이터 없음]` |
| 3 | 거래 검색 `search` | `search [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--category C] [--type income\|expense] [--q 키워드] [--tag 태그] [--limit N]` (조건은 AND 로 결합) | 조건에 맞는 거래 표(최신순) + `검색 결과 N건`<br>없으면 `[검색 결과 없음]`, `--from` 이 `--to` 보다 늦으면 `[오류]` |
| 4 | 월별 요약 `summary` | `summary --month YYYY-MM [--top N]` (기본 3) | `총 수입` / `총 지출` / `잔액(총수입-총지출)` + `지출 TOP N` (카테고리, 금액, 비율)<br>거래가 없는 달은 `[데이터 없음] YYYY-MM 에 등록된 거래가 없습니다.` |
| 5 | 예산 설정/조회 `budget` | `budget set --month YYYY-MM --amount 금액` (같은 달은 덮어씀)<br>`budget show --month YYYY-MM`, `budget list` | `[저장 완료] 2024-01 예산 500,000원`<br>이후 `summary` 에 `예산: 500,000원 (사용률 43.0%)` 표시. 80% 이상이면 `[주의]`, 초과하면 `[경고] 예산을 N원 초과했습니다!` |
| 6 | 카테고리 관리 `category` | `category list`<br>`category add [이름]` (이름 생략 시 `카테고리명:` 대화형)<br>`category remove [이름] [--replace 대체카테고리]` | 목록: `- food` 형식<br>추가: `[저장 완료] category=cafe` (중복이면 `[오류]`)<br>삭제: `[삭제 완료] category=food`. **사용 중이면 삭제를 막고** 사용 건수와 `--replace` 사용법을 안내. `--replace` 를 주면 `[이동 완료] N건 ... 변경` 후 삭제 |
| 7 | 거래 수정 `update` | **옵션 방식으로 고정**: `update --id <id> [--date] [--type] [--category] [--amount] [--memo] [--tags]` (지정한 항목만 변경, `--memo ""` 로 지우기) | 성공: `[수정 완료] id=...` + `이전:` / `이후:` 비교<br>실패: 없는 id → `[오류] 없는 데이터입니다: id=...` (종료 코드 3), 수정 항목 없음 → `[오류]` |
| 8 | 거래 삭제 `delete` | `delete --id <id>` | 성공: `[삭제 완료] TX-000003 \| 2024-01-12 \| ...`<br>실패: 없는 id → `[오류] 없는 데이터입니다: id=...` (종료 코드 3) |
| 9 | 가져오기/내보내기 `import` / `export` | `import --from <csv>`<br>`export --out <csv> --month YYYY-MM` 또는 `export --out <csv> --from YYYY-MM-DD --to YYYY-MM-DD` (기간 조건 필수, 검색 조건도 함께 사용 가능) | import: `[완료] imported=N, skipped=M` (잘못된 행은 `[건너뜀] n행: 사유`)<br>export: `[완료] export.csv (N records)` → 헤더가 포함된 UTF-8 CSV 파일 생성<br>기간 조건이 없으면 `[오류]` |

**추가 조건 (최종 결과물의 필수 구성)**

| 조건 | 충족 내용 |
| --- | --- |
| 데이터는 3개 이상 파일로 영구 저장 | `data/transactions.jsonl`, `data/categories.jsonl`, `data/budgets.jsonl` (JSONL). 첫 실행 시 자동 생성, `--data-dir` 로 위치 변경 |
| README 에 실행 방법 | [1. 실행 방법](#1-실행-방법) |
| README 에 저장 파일 위치/형식 | [5. 저장 파일 위치/형식](#5-저장-파일-위치형식) |
| README 에 주요 명령 예시 | [2. 명령 요약](#2-명령-요약), [3. 주요 명령 예시](#3-주요-명령-예시) |
| README 에 import/export CSV 스키마 | [6. import/export CSV 스키마](#6-importexport-csv-스키마) |

### 주요 요구/제약 사항 체크리스트

- [x] 실행: `python -m budget_app <command> [options]`, 모든 명령 `--help` 지원
- [x] 입력 기본은 대화형(`add`, 이름 생략 시 `category add/remove`), 조회/입출력/삭제/수정은 옵션 인자
- [x] 데이터 모델: `Transaction` dataclass (id, type, date, amount, category, memo, tags) + 2개 이상 클래스
- [x] 입력 검증: 날짜 형식, 음수/0 금액, 허용되지 않은 type, 존재하지 않는 category
- [x] 저장: **JSONL** 선택, 3개 파일 분리, 기본 `./data`, `--data-dir` 로 변경 가능
- [x] 초기 실행: 파일 자동 생성 + 안내 메시지, 카테고리가 비어 있으면 **기본 카테고리 자동 생성(안 A)**
- [x] update/delete: 임시 파일에 전체 재작성 후 `os.replace` 로 **원자적 교체**
- [x] 데코레이터: 예외 처리 / 실행 로그 / 실행 시간 측정 3종 구현·적용
- [x] 오류는 스택트레이스 대신 `[오류] 원인` + `[힌트] 해결 방법`, 정상 0 / 오류 0 이 아닌 종료 코드
- [x] 모듈 분리: 모델 / 검증 / 저장소 / 서비스 / CLI / 포맷터 / 데코레이터 / 예외
- [x] 외부 라이브러리 없음(표준 라이브러리만)

### 보너스 과제

| 보너스 | 구현 |
| --- | --- |
| 백업 기능 | ✅ `backup` → `data/backups/YYYYMMDD-HHMMSS/` 에 3개 파일 복사 |
| 반복 내역 기능 | ❌ 미구현 |
| 출력 포맷 테이블 정렬 | ✅ `formatters.py` — 한글(2칸 폭)까지 고려한 열 정렬 |
| 저장 원자성 강화 | ✅ `storage.atomic_write_lines` — 임시 파일 + fsync + `os.replace` |

### 학습 목표 (스스로 설명할 수 있어야 하는 것)
1. 파일 기반 저장(JSONL/CSV)으로 CRUD/검색/요약/입출력 구현 → [5. 저장 파일](#5-저장-파일-위치형식)
2. 모델/저장소/서비스/CLI 계층의 책임 → [7. 설계 설명](#7-설계-설명)
3. `yield` 제너레이터로 대용량 파일을 스트리밍하는 이유와 동작 → [7.2](#72-제너레이터-스트리밍)
4. 데코레이터로 공통 관심사(로그/예외/시간) 분리 → [7.3](#73-데코레이터로-공통-관심사-분리)
5. 타입 힌트로 입출력 계약을 명확히 했을 때의 이점 → [7.4](#74-타입-힌트로-계약-명확화)

---

## 1. 실행 방법

```bash
# Python 3.10 이상, 설치할 패키지 없음
python -m budget_app --help              # 전체 명령 목록
python -m budget_app <command> --help    # 명령별 사용법
python -m budget_app --data-dir ./mydata list   # 저장 폴더 변경 (명령 뒤에 써도 됨)
python -m budget_app --verbose list      # 실행 로그/소요 시간을 화면에도 출력

# 테스트
python -m unittest discover -s tests -v
```

> **옵션 표기**: 리눅스(GNU) 표준을 따라 긴 옵션은 `--limit`, `--month` 처럼 `--` 로, 도움말은 `-h/--help` 로 통일했습니다.

## 2. 명령 요약

| 명령 | 사용법 | 입력 방식 |
| --- | --- | --- |
| add | `add` | 대화형 |
| list | `list [--limit N]` (기본 20) | 옵션 |
| search | `search [--from D] [--to D] [--category C] [--type T] [--q KW] [--tag TAG] [--limit N]` | 옵션 |
| summary | `summary --month YYYY-MM [--top N]` (기본 3) | 옵션 |
| budget | `budget set --month YYYY-MM --amount N` / `budget show --month YYYY-MM` / `budget list` | 옵션 |
| category | `category list` / `category add [NAME]` / `category remove [NAME] [--replace OTHER]` | 이름 생략 시 대화형 |
| update | `update --id ID [--date] [--type] [--category] [--amount] [--memo] [--tags]` | **옵션 방식(고정)** |
| delete | `delete --id ID` | 옵션 |
| import | `import --from FILE.csv` | 옵션 |
| export | `export --out FILE.csv (--month YYYY-MM \| --from D --to D) [검색 조건]` | 옵션 |
| backup | `backup` | - |

### update 규칙 (옵션 방식으로 고정)
- `--id` 는 필수, 나머지는 **지정한 항목만** 변경합니다. 아무 항목도 없으면 오류.
- `--memo ""`, `--tags ""` 처럼 빈 문자열을 주면 메모/태그를 지웁니다.
- 바꾸려는 값도 add 와 같은 검증(날짜 형식, 양수 금액, 등록된 카테고리)을 거칩니다.

### 카테고리 삭제 규칙
- 해당 카테고리를 쓰는 거래가 있으면 **삭제를 막고** 건수와 함께 `--replace` 사용을 안내합니다.
- `category remove food --replace etc` → 거래들의 카테고리를 `etc` 로 바꾼 뒤(원자적 재작성) `food` 를 삭제합니다.

## 3. 주요 명령 예시

```text
$ python -m budget_app add
[초기화] 저장 폴더를 만들었습니다: data
[초기화] 기본 카테고리를 생성했습니다: food, transport, rent, salary, etc
새 거래를 입력하세요. (Ctrl+C 로 취소)
날짜(YYYY-MM-DD): 2024-13-40
[오류] 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD): '2024-13-40'
[힌트] 예: 2024-01-15
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
  등록된 카테고리: food, transport, rent, salary, etc
카테고리: food
금액(양수): 15000
메모(선택): 점심 김밥
태그(쉼표로 구분, 없으면 엔터): meal, lunch
[저장 완료] id=TX-000001

$ python -m budget_app list --limit 3
ID        | 날짜       | 타입    | 카테고리  |      금액 | 메모      | 태그
----------+------------+---------+-----------+-----------+-----------+-----------
TX-000001 | 2024-01-15 | expense | food      |    15,000 | 점심 김밥 | meal,lunch
TX-000002 | 2024-01-14 | income  | salary    | 3,000,000 | 월급      |
TX-000003 | 2024-01-12 | expense | transport |    20,000 |           |

최신순 3건 표시 (--limit 3)

$ python -m budget_app search --type expense --q 김밥
$ python -m budget_app search --from 2024-01-01 --to 2024-01-31 --category food --tag meal

$ python -m budget_app budget set --month 2024-01 --amount 500000
[저장 완료] 2024-01 예산 500,000원

$ python -m budget_app summary --month 2024-01 --top 3
=== 2024-01 월별 요약 ===
총 수입 : 3,000,000원
총 지출 :   485,000원
잔액    : 2,515,000원
예산: 500,000원 (사용률 97.0%)
[주의] 예산의 97.0%를 사용했습니다. 남은 예산 15,000원

지출 TOP 3
1) rent       450,000원  (92.8%)
2) transport   20,000원  (4.1%)
3) food        15,000원  (3.1%)

$ python -m budget_app summary --month 2024-02
=== 2024-02 월별 요약 ===
[데이터 없음] 2024-02 에 등록된 거래가 없습니다.

$ python -m budget_app update --id TX-000001 --amount 18000 --tags meal
[수정 완료] id=TX-000001
  이전: TX-000001 | 2024-01-15 | expense | food | 15,000 | 점심 김밥 | meal,lunch
  이후: TX-000001 | 2024-01-15 | expense | food | 18,000 | 점심 김밥 | meal

$ python -m budget_app delete --id TX-000099
[오류] 없는 데이터입니다: id=TX-000099
[힌트] list 또는 search 로 id 를 확인하세요.

$ python -m budget_app category add cafe
[저장 완료] category=cafe
$ python -m budget_app category remove food
[오류] 'food' 카테고리를 사용하는 거래가 1건 있어 삭제할 수 없습니다.
[힌트] 대체 카테고리를 지정하세요. 예: category remove food --replace etc
$ python -m budget_app category remove food --replace cafe
[이동 완료] 1건의 거래를 'food' → 'cafe' 로 변경했습니다.
[삭제 완료] category=food

$ python -m budget_app export --out export.csv --month 2024-01
[완료] export.csv (3 records)

$ python -m budget_app import --from import.csv
  [건너뜀] 3행: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD): '2024-02-30'
  [건너뜀] 4행: 등록되지 않은 카테고리 'nope'
[힌트] 건너뛴 행은 위 사유를 고친 뒤 다시 import 하세요.
[완료] imported=1, skipped=2

$ python -m budget_app backup
[백업 완료] data/backups/20240131-235959 (transactions.jsonl, categories.jsonl, budgets.jsonl)
```

## 4. 종료 코드

| 코드 | 의미 |
| --- | --- |
| 0 | 정상 종료 (`--help` 포함) |
| 1 | 입력 검증 오류 / 기타 오류 |
| 2 | 명령·옵션 사용법 오류 (알 수 없는 명령, 잘못된 옵션 값) |
| 3 | 없는 데이터 (없는 id, 없는 카테고리, 없는 import 파일) |
| 4 | 파일 저장소 읽기/쓰기 오류 |
| 130 | 사용자가 Ctrl+C 로 취소 |

모든 오류는 스택트레이스 없이 `[오류] 원인` + `[힌트] 해결 방법` 형식으로 stderr 에 출력됩니다.

## 5. 저장 파일 위치/형식

- 기본 폴더: `./data` (실행 위치 기준). `--data-dir <경로>` 로 변경.
- 포맷: **JSONL** (UTF-8, 한 줄 = JSON 객체 1개). 첫 실행 시 3개 파일을 자동 생성합니다.

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 내역 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `app.log` | 실행 로그 (데코레이터가 기록) | `2024-01-15 12:00:00 INFO start cmd_list` |
| `backups/<타임스탬프>/` | `backup` 결과 | 위 3개 파일의 복사본 |

- **Transaction 필드**: `id`(`TX-` + 6자리, 유일), `type`(`income`/`expense`), `date`(YYYY-MM-DD), `amount`(양의 정수), `category`(등록된 카테고리), `memo`(선택), `tags`(선택, 문자열 배열)
- id 는 저장된 최대 번호 + 1 로 발급합니다.
- 손상된 줄은 경고(`[경고] transactions.jsonl:7 줄이 손상되어 건너뜁니다.`)를 출력하고 건너뜁니다. 프로그램은 멈추지 않습니다.
- **추가(add/import)** 는 파일 끝에 append, **수정/삭제/카테고리 대체/예산 설정** 은 임시 파일에 전체를 다시 쓴 뒤 `os.replace` 로 교체합니다. 쓰는 도중 오류가 나도 원본은 그대로 남습니다.

## 6. import/export CSV 스키마

공통: **UTF-8, 첫 줄은 헤더**, 구분자는 쉼표(`,`). 쉼표가 들어간 값은 큰따옴표로 감쌉니다(표준 CSV 규칙).

| column | required | 설명 |
| --- | --- | --- |
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 |

```csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,lunch"
2024-01-25,income,salary,3000000,월급,
```

- **import**: 행마다 add 와 같은 검증을 하고, 실패한 행은 `n행: 사유` 와 함께 건너뜁니다(`skipped`). 유효한 행에는 새 id 가 발급됩니다. 필수 헤더가 없으면 아무것도 가져오지 않고 오류로 종료합니다. BOM 이 있는 UTF-8(엑셀 저장)도 읽습니다.
- **export**: `--month` 또는 `--from/--to` 중 하나 이상이 필수입니다. `--category/--type/--q/--tag` 조건도 함께 쓸 수 있습니다. 날짜 오름차순으로 기록하며, export 결과를 그대로 import 할 수 있습니다.

## 7. 설계 설명

### 7.1 모듈 구조와 계층 책임

```
budget_app/
├── __main__.py    # python -m budget_app 진입점 (sys.exit(main()))
├── cli.py         # [CLI]    argparse, 대화형 입력, 명령 핸들러, 의존성 조립(App)
├── formatters.py  # [출력]   테이블/요약 문자열 생성 (한글 폭 정렬)
├── services.py    # [서비스] 비즈니스 규칙: 카테고리 존재 확인, 사용 중 카테고리 처리, 요약 집계, CSV, 백업
├── storage.py     # [저장소] JSONL 파일 I/O: 스트리밍 읽기, append, 원자적 재작성
├── models.py      # [모델]   Transaction, Budget, TransactionFilter, MonthlySummary, ImportResult (dataclass)
├── validators.py  # [검증]   문자열 → 정규화된 값 (대화형/옵션/CSV 공통 규칙)
├── decorators.py  # [공통]   handle_errors, log_execution, measure_time
└── errors.py      # [예외]   AppError(message, hint) 와 하위 예외(종료 코드 포함)
```

의존 방향은 `cli → services → storage → models` 한쪽으로만 흐릅니다.
- **모델**: 데이터 구조만 정의합니다. 파일이나 화면을 모릅니다.
- **저장소**: "어떻게 저장하나"만 압니다. JSONL 을 CSV 나 SQLite 로 바꿔도 이 파일만 바뀝니다.
- **서비스**: "무엇이 허용되나"를 압니다(예: 사용 중인 카테고리는 대체 없이 못 지움). 출력 문구는 모릅니다.
- **CLI**: 사용자에게 묻고 결과를 보여 줍니다. 규칙은 서비스에 맡깁니다.

덕분에 테스트에서 서비스/저장소를 CLI 없이 직접 검증할 수 있습니다.

### 7.2 제너레이터 스트리밍

```python
# storage.py
def stream(self) -> Iterator[dict[str, Any]]:
    with self.path.open("r", encoding="utf-8") as f:
        for line in f:                 # 파일 객체도 한 줄씩 읽는 이터레이터
            ...
            yield json.loads(line)     # 한 건 넘기고 여기서 멈춤 → 다음 요청 때 재개
```

- `yield` 를 쓰면 함수가 값을 하나 내보내고 **멈췄다가**, 소비자가 다음 값을 요청할 때 이어서 실행됩니다. 그래서 메모리에는 **현재 한 줄**만 올라갑니다. 거래가 100만 건이어도 메모리 사용량이 일정합니다.
- 필터도 제너레이터로 연결합니다(`iter_all → iter_matching → 집계/정렬`). 중간 리스트가 생기지 않습니다.
- `list --limit N` 은 `heapq.nlargest(N, generator)` 로 **상위 N개만** 유지하면서 최신순을 만듭니다. 전체를 정렬하지 않으므로 O(N) 메모리면 됩니다.
- `summary` 는 한 번의 순회로 수입/지출/카테고리별 합계를 동시에 집계합니다.
- 수정/삭제도 `rewrite_each(transform)` 가 **원본을 스트리밍으로 읽으면서 임시 파일에 바로 씁니다**. 전체를 메모리에 올리지 않고 재작성합니다.
- 예외: `search` 를 `--limit` 없이 실행하면 정렬을 위해 **조건에 맞는 결과만** 모읍니다. `export` 도 날짜순으로 쓰기 위해 같은 방식을 씁니다.

### 7.3 데코레이터로 공통 관심사 분리

| 데코레이터 | 적용 위치 | 역할 |
| --- | --- | --- |
| `@handle_errors` | `cli.main` | `AppError` → `[오류]/[힌트]` 출력 + 종료 코드, Ctrl+C → 130, 예상 못한 예외도 스택트레이스 없이 요약 (상세는 app.log) |
| `@log_execution` | 모든 `cmd_*` 핸들러 | 명령 시작/성공/실패를 `app.log` 에 기록 |
| `@measure_time` | `LedgerService.latest/search`, `ReportService.monthly_summary`, `CsvService.import_csv/export_csv` | 실행 시간(ms)을 로그로 기록 (`--verbose` 면 화면에도) |

이렇게 나누면 핸들러는 try/except 나 로그 코드 없이 "할 일"만 담습니다. 오류 출력 형식을 바꾸고 싶을 때도 데코레이터 한 곳만 고치면 됩니다.

### 7.4 타입 힌트로 계약 명확화

```python
def parse_type(value: str) -> TxType: ...                   # TxType = Literal["income", "expense"]
def search(self, flt: TransactionFilter, limit: int | None = None) -> list[Transaction]: ...
def iter_all(self) -> Iterator[Transaction]: ...              # 리스트가 아니라 스트림임을 시그니처로 표현
def rewrite_each(self, transform: Callable[[Transaction], Transaction | None]) -> None: ...  # None = 삭제
def handle_errors(func: Callable[P, int]) -> Callable[P, int]: ...  # ParamSpec 으로 원래 시그니처 보존
```

- `Literal` 로 허용 값이 문서이자 정적 검사 대상이 됩니다. `"expence"` 같은 오타를 mypy/IDE 가 잡아 줍니다.
- `Iterator[...]` 반환 타입만 봐도 "한 번만 순회 가능한 스트림"임을 알 수 있습니다. `int | None` 은 "없을 수 있음"을 호출자에게 강제합니다.
- `TransactionRecord(TypedDict)` 로 JSONL 한 줄의 구조를 코드에 고정했습니다.
- `ParamSpec` 을 써서 데코레이터를 씌워도 원래 함수의 인자 타입 정보가 사라지지 않습니다.

## 8. 테스트

`tests/test_budget_app.py` (unittest, 22개): 입력 검증, 첫 실행 초기화, 대화형 재입력, 최신순/limit, 검색 조건, 요약 + 예산 경고, 데이터 없는 달, update/delete 및 없는 id, 사용 중 카테고리 삭제, CSV 왕복(쉼표 포함 값), 잘못된 행 skip, 종료 코드/스택트레이스 미출력, 손상된 줄 건너뛰기, **재작성 중 오류 시 원본 보존**, 백업.

```bash
python -m unittest discover -s tests -v
```
