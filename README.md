# 콘솔 가계부 (budget_app)

파일 입출력 기반의 **콘솔 가계부**입니다. 수입/지출 기록, 수정/삭제, 검색, 월별 요약, 카테고리 관리, 예산 초과 경고, CSV 가져오기/내보내기, 반복 내역 자동 생성, 백업을 지원합니다.
표준 라이브러리만 사용하며(Python 3.10+), 제너레이터 스트리밍 · 데코레이터 · 타입 힌트 · 계층 분리로 "예외 상황에서도 데이터가 안전한 작은 서비스"를 목표로 설계했습니다.

> 과제 미션: '작은 서비스'란 기능이 많은 것이 아니라 **예외 상황에서도 데이터가 안전한 것**이다.

## 목차

1. [실행 방법](#1-실행-방법)
2. [명령 요약](#2-명령-요약)
3. [기능별 상세](#3-기능별-상세) — add · list · search · summary · budget · category · update · delete · import/export
4. [데이터 저장](#4-데이터-저장) — 저장 파일, 재실행 후 유지 확인
5. [종료 코드](#5-종료-코드)
6. [설계 설명](#6-설계-설명)
7. [보너스 과제 상세](#7-보너스-과제-상세)
8. [테스트](#8-테스트)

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

> **실행 위치**: `budget_app/` 폴더가 있는 **프로젝트 폴더(이 README 가 있는 곳)** 에서 실행합니다. 다른 폴더에서 실행하면 `No module named budget_app` 오류가 납니다.
>
> **`-m` 이 필요한 이유**: `budget_app` 은 파일 하나가 아니라 여러 모듈로 된 **패키지(폴더)** 입니다. `python -m budget_app` 은 "budget_app 을 **패키지로** 불러온 뒤 그 안의 `__main__.py` 를 실행하라"는 뜻입니다. 패키지 안의 모듈들은 `from .cli import main` 처럼 같은 패키지 기준의 상대 import 를 쓰기 때문에, 패키지로 실행해야만 동작합니다. `-m` 없이 `python budget_app` 이나 `python budget_app/__main__.py` 로 실행하면 `__main__.py` 가 패키지 밖의 단독 파일로 실행되어 다음 오류가 납니다.
>
> ```text
> ImportError: attempted relative import with no known parent package
> ```
>
> **macOS**: `python` 명령이 없으면 `python3 -m budget_app ...` 으로 실행합니다(README 의 `python` 은 `python3` 로 바꿔 읽으면 됩니다).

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
| recurring | `recurring add` / `recurring list` / `recurring remove --id RC-0001` / `recurring apply --month YYYY-MM` | add 는 대화형, 나머지는 옵션 |
| backup | `backup` | - |

### 2.1 update 규칙 (옵션 방식으로 고정)
- `--id` 는 필수, 나머지는 **지정한 항목만** 변경합니다. 아무 항목도 없으면 오류.
- `--memo ""`, `--tags ""` 처럼 빈 문자열을 주면 메모/태그를 지웁니다.
- 바꾸려는 값도 add 와 같은 검증(날짜 형식, 양수 금액, 등록된 카테고리)을 거칩니다.

### 2.2 카테고리 삭제 규칙
- 해당 카테고리를 쓰는 거래나 반복 내역이 있으면 **삭제를 막고** 건수와 함께 `--replace` 사용을 안내합니다.
- `category remove food --replace etc` → 거래와 반복 내역의 카테고리를 `etc` 로 바꾼 뒤(원자적 재작성) `food` 를 삭제합니다.

각 명령의 자세한 입력/요청과 실제 출력/화면은 [3. 기능별 상세](#3-기능별-상세), 보너스 명령(`recurring`, `backup`)은 [7. 보너스 과제 상세](#7-보너스-과제-상세) 에 있습니다.

## 3. 기능별 상세

각 기능의 **입력/요청**은 실행할 명령이고, **출력/화면**은 빈 폴더에서 3.1 부터 순서대로 실제로 실행해 캡처한 결과입니다. 대화형 입력값도 화면에 보이는 그대로 포함했고, 오류일 때는 `echo $?` 로 종료 코드를 함께 보였습니다([5. 종료 코드](#5-종료-코드)).

### 3.1 거래 추가 (`add`)

날짜/타입/카테고리/금액/메모/태그를 **대화형으로** 순서대로 입력합니다. 잘못된 값은 `[오류]` + `[힌트]` 를 보여 주고 같은 항목을 다시 묻습니다.

**입력/요청**

```bash
python -m budget_app add
# 날짜(YYYY-MM-DD) → 타입(income/expense) → 카테고리(등록된 것만) → 금액(양수) → 메모(선택) → 태그(쉼표 구분, 선택)
```

**출력/화면**

```text
$ python -m budget_app add
새 거래를 입력하세요. (Ctrl+C 로 취소)
날짜(YYYY-MM-DD): 2024-13-40
[오류] 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD): '2024-13-40'
[힌트] 예: 2024-01-15
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): spend
[오류] 허용되지 않은 타입입니다: 'spend'
[힌트] income 또는 expense 중 하나를 입력하세요.
타입(income/expense): expense
  등록된 카테고리: food, transport, rent, salary, etc, cafe, travel
카테고리: coffee
[오류] 등록되지 않은 카테고리입니다: 'coffee'
[힌트] 사용 가능: food, transport, rent, salary, etc, cafe, travel / 새 카테고리는 'category add coffee' 로 등록하세요.
카테고리: food
금액(양수): -5000
[오류] 금액은 0보다 커야 합니다: -5000
[힌트] 양수 금액을 입력하세요. 예: 15000
금액(양수): 15000
메모(선택): 점심 김밥
태그(쉼표로 구분, 없으면 엔터): meal, lunch
[저장 완료] id=TX-000001

$ python -m budget_app add
새 거래를 입력하세요. (Ctrl+C 로 취소)
날짜(YYYY-MM-DD): 2024-01-14
타입(income/expense): income
  등록된 카테고리: food, transport, rent, salary, etc, cafe, travel
카테고리: salary
금액(양수): 3000000
메모(선택): 1월 월급
태그(쉼표로 구분, 없으면 엔터): 
[저장 완료] id=TX-000002
```

### 3.2 거래 목록 (`list`)

최신순(날짜 → 같은 날은 등록 순서)으로 출력합니다. 파일을 한 줄씩 읽는 제너레이터로 처리하고 상위 N건만 메모리에 둡니다.

**입력/요청**

```bash
python -m budget_app list               # 기본 20건
python -m budget_app list --limit 5     # 최신 5건
```

**출력/화면**

```text
$ python -m budget_app list --limit 5
ID        | 날짜       | 타입    | 카테고리 |    금액 | 메모          | 태그
----------+------------+---------+----------+---------+---------------+-----------
TX-000008 | 2024-02-03 | expense | food     |  80,000 | 장보기        | mart
TX-000007 | 2024-02-01 | expense | rent     | 450,000 | 2월 월세      | fixed
TX-000006 | 2024-01-22 | expense | cafe     |   4,500 | 라떼          | coffee
TX-000005 | 2024-01-20 | expense | food     |  30,000 | 저녁 김치찌개 | meal
TX-000001 | 2024-01-15 | expense | food     |  15,000 | 점심 김밥     | meal,lunch

최신순 5건 표시 (--limit 5)
```

### 3.3 거래 검색 (`search`)

조건은 모두 AND 로 결합되며 결과는 최신순입니다.

**입력/요청**

```bash
python -m budget_app search --from 2024-01-01 --to 2024-01-31   # 기간
python -m budget_app search --category food                      # 카테고리
python -m budget_app search --type expense                       # 타입
python -m budget_app search --q 김밥                              # 메모 키워드(부분 일치)
python -m budget_app search --tag meal                           # 태그(정확히 일치)
python -m budget_app search --type expense --q 김 --limit 10     # 조합 + 최대 건수
```

**출력/화면**

```text
$ python -m budget_app search --type expense --q 김
ID        | 날짜       | 타입    | 카테고리 |   금액 | 메모          | 태그
----------+------------+---------+----------+--------+---------------+-----------
TX-000005 | 2024-01-20 | expense | food     | 30,000 | 저녁 김치찌개 | meal
TX-000001 | 2024-01-15 | expense | food     | 15,000 | 점심 김밥     | meal,lunch

검색 결과 2건 (최신순)

$ python -m budget_app search --from 2024-01-01 --to 2024-01-31 --tag meal
ID        | 날짜       | 타입    | 카테고리 |   금액 | 메모          | 태그
----------+------------+---------+----------+--------+---------------+-----------
TX-000005 | 2024-01-20 | expense | food     | 30,000 | 저녁 김치찌개 | meal
TX-000001 | 2024-01-15 | expense | food     | 15,000 | 점심 김밥     | meal,lunch

검색 결과 2건 (최신순)

$ python -m budget_app search --category travel
[검색 결과 없음] 조건에 맞는 거래가 없습니다.

$ python -m budget_app search --from 2024-01-31 --to 2024-01-01
[오류] 기간이 올바르지 않습니다: 2024-01-31 > 2024-01-01
[힌트] --from 날짜가 --to 날짜보다 이전이어야 합니다.
$ echo $?
1
```

### 3.4 월별 요약 (`summary`)

총수입/총지출/잔액과 카테고리별 지출 TOP N 을 보여 줍니다. 예산이 있으면 사용률과 초과 경고를 함께, 거래가 없는 달은 `[데이터 없음]` 을 출력합니다.

**입력/요청**

```bash
python -m budget_app summary --month 2024-01 --top 3   # TOP N 기본 3
python -m budget_app summary --month 2024-02           # 예산 초과 달
python -m budget_app summary --month 2024-03           # 거래가 없는 달
```

**출력/화면**

```text
$ python -m budget_app summary --month 2024-01 --top 3
=== 2024-01 월별 요약 ===
총 수입 : 3,000,000원
총 지출 :   219,500원
잔액    : 2,780,500원
예산: 500,000원 (사용률 43.9%)

지출 TOP 3
1) rent       150,000원  (68.3%)
2) food        45,000원  (20.5%)
3) transport   20,000원  (9.1%)

$ python -m budget_app summary --month 2024-02
=== 2024-02 월별 요약 ===
총 수입 :        0원
총 지출 :  530,000원
잔액    : -530,000원
예산: 400,000원 (사용률 132.5%)
[경고] 예산을 130,000원 초과했습니다!

지출 TOP 3
1) rent  450,000원  (84.9%)
2) food   80,000원  (15.1%)

$ python -m budget_app summary --month 2024-03
=== 2024-03 월별 요약 ===
[데이터 없음] 2024-03 에 등록된 거래가 없습니다.
```

### 3.5 예산 설정/조회 (`budget`)

월 예산을 `budgets.jsonl` 에 저장합니다(같은 달은 덮어씀). 결과는 위 `summary` 의 예산 사용률/경고로 확인합니다.

**입력/요청**

```bash
python -m budget_app budget set --month 2024-01 --amount 500000
python -m budget_app budget show --month 2024-01
python -m budget_app budget list
```

**출력/화면**

```text
$ python -m budget_app budget set --month 2024-01 --amount 500000
[저장 완료] 2024-01 예산 500,000원

$ python -m budget_app budget set --month 2024-02 --amount 400000
[저장 완료] 2024-02 예산 400,000원

$ python -m budget_app budget show --month 2024-01
2024-01 예산: 500,000원

$ python -m budget_app budget list
- 2024-01: 500,000원
- 2024-02: 400,000원
```

### 3.6 카테고리 관리 (`category`)

처음 실행하면 기본 카테고리를 자동으로 만듭니다. **사용 중인 카테고리는 삭제를 막고**, `--replace` 로 대체 카테고리를 주면 거래를 옮긴 뒤 삭제합니다.

**입력/요청**

```bash
python -m budget_app category list
python -m budget_app category add cafe          # 이름을 바로 입력
python -m budget_app category add               # 이름 생략 시 대화형 입력
python -m budget_app category remove travel
python -m budget_app category remove cafe --replace food   # 사용 중이면 대체 카테고리 필요
```

**출력/화면**

```text
$ python -m budget_app category list
[초기화] 저장 폴더를 만들었습니다: data
[초기화] 기본 카테고리를 생성했습니다: food, transport, rent, salary, etc
- food
- transport
- rent
- salary
- etc

$ python -m budget_app category add cafe
[저장 완료] category=cafe

$ python -m budget_app category add
카테고리명: travel
[저장 완료] category=travel

$ python -m budget_app category add cafe
[오류] 이미 존재하는 카테고리입니다: 'cafe'
[힌트] category list 로 목록을 확인하세요.
$ echo $?
1

$ python -m budget_app category remove travel
[삭제 완료] category=travel

$ python -m budget_app category remove cafe
[오류] 'cafe' 카테고리를 사용하는 거래 1건이 있어 삭제할 수 없습니다.
[힌트] 대체 카테고리를 지정하세요. 예: category remove cafe --replace etc
$ echo $?
1

$ python -m budget_app category remove cafe --replace food
[이동 완료] 1건의 거래를 'cafe' → 'food' 로 변경했습니다.
[삭제 완료] category=cafe

$ python -m budget_app category list
- food
- transport
- rent
- salary
- etc
```

### 3.7 거래 수정 (`update`)

**옵션 방식으로 고정**했습니다. `--id` 는 필수이고, 지정한 항목만 바뀝니다. `--memo ""`, `--tags ""` 는 값을 지웁니다.

**입력/요청**

```bash
python -m budget_app update --id TX-000003 --amount 25000 --memo 택시 --tags late
# 변경 가능: --date YYYY-MM-DD --type income|expense --category C --amount N --memo M --tags a,b
```

**출력/화면**

```text
$ python -m budget_app update --id TX-000003 --amount 25000 --memo 택시 --tags late
[수정 완료] id=TX-000003
  이전: TX-000003 | 2024-01-12 | expense | transport | 20,000 | - | -
  이후: TX-000003 | 2024-01-12 | expense | transport | 25,000 | 택시 | late

$ python -m budget_app update --id TX-000099 --amount 1000
[오류] 없는 데이터입니다: id=TX-000099
[힌트] list 또는 search 로 id 를 확인하세요.
$ echo $?
3

$ python -m budget_app update --id TX-000003
[오류] 수정할 항목이 없습니다.
[힌트] 예: update --id TX-000001 --amount 20000 (--date/--type/--category/--amount/--memo/--tags)
$ echo $?
1

$ python -m budget_app update --id TX-000003 --category coffee
[오류] 등록되지 않은 카테고리입니다: 'coffee'
[힌트] 사용 가능: food, transport, rent, salary, etc / 새 카테고리는 'category add coffee' 로 등록하세요.
$ echo $?
1
```

### 3.8 거래 삭제 (`delete`)

없는 id 는 `없는 데이터` 로 처리하고 종료 코드 3 을 돌려줍니다.

**입력/요청**

```bash
python -m budget_app delete --id TX-000006
```

**출력/화면**

```text
$ python -m budget_app delete --id TX-000006
[삭제 완료] TX-000006 | 2024-01-22 | expense | food | 4,500 | 라떼 | coffee

$ python -m budget_app delete --id TX-000006
[오류] 없는 데이터입니다: id=TX-000006
[힌트] list 또는 search 로 id 를 확인하세요.
$ echo $?
3
```

### 3.9 가져오기/내보내기 (`import` / `export`)

CSV 파일의 거래를 가계부로 가져오거나(`import`), 가계부의 거래를 CSV 파일로 내보냅니다(`export`). CSV 형식(스키마)부터 파일 만들기, import, export 순서로 설명합니다.

| 명령 | 방향 | 필수 옵션 | 선택 옵션 |
| --- | --- | --- | --- |
| `import --from <CSV 경로>` | CSV 파일 → 가계부 | `--from` | 없음 |
| `export --out <CSV 경로>` | 가계부 → CSV 파일 | `--out`, 그리고 `--month` 또는 `--from/--to` | `--category`, `--type`, `--q`, `--tag` |

> `<CSV 경로>` 는 실제 파일 경로로 바꿔 입력합니다(예: `my.csv`). 꺾쇠 `< >` 를 그대로 입력하면 셸이 파일 입력 기호로 해석해 `no such file or directory` 오류가 납니다.

3.9.2, 3.9.3 ①②, 3.9.5 는 **빈 폴더에서 처음부터 따라 한 화면**이고, 3.9.3 ③ 과 3.9.4 는 3.1~3.8 데이터에 이어서 실행한 화면입니다.

#### 3.9.1 CSV 스키마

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

**import 가 읽을 수 있는 파일과 없는 파일**

| 경우 | 결과 |
| --- | --- |
| 컬럼 순서가 다름 (`amount,date,category,type`) | 읽음. 헤더 이름으로 칸을 찾습니다 |
| `memo`, `tags` 컬럼이 없음 | 읽음. 빈 값으로 처리합니다 |
| 모르는 컬럼이 더 있음 | 그 컬럼만 무시하고 읽습니다 |
| 금액에 쉼표 (`"12,000"`) | 12000 으로 읽습니다 |
| UTF-8 BOM (엑셀 "CSV UTF-8" 저장) | 읽음 |
| 필수 컬럼(`date,type,category,amount`) 누락 | **파일 전체 거부** (종료 코드 1) |
| 구분자가 쉼표가 아님 (`;` 등) | **파일 전체 거부** (한 줄이 컬럼 하나로 읽혀 필수 컬럼 누락) |
| UTF-8 이 아님 (CP949/EUC-KR) | **파일 전체 거부** (`UTF-8 로 읽을 수 없는 파일입니다`) |
| 날짜가 `YYYY-MM-DD` 가 아님, 타입이 `income/expense` 가 아님, 미등록 카테고리, 금액 0 이하 | **그 행만 건너뜀**, 나머지 행은 가져옴 |

#### 3.9.2 CSV 파일 만들기

텍스트 편집기로 만들어 UTF-8 로 저장해도 되고, 터미널에서 `cat` 과 heredoc(`<<`)으로 바로 만들 수도 있습니다. 아래 명령을 Basic2-1 폴더에서 그대로 붙여 넣으면 `my.csv` 가 생깁니다.

**입력/요청**

```bash
cat > my.csv << 'EOF'
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,lunch"
2024-01-25,income,salary,3000000,월급,
EOF
cat my.csv          # 만들어진 파일 확인
```

**출력/화면**

```text
$ cat > my.csv << 'EOF'
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,lunch"
2024-01-25,income,salary,3000000,월급,
EOF

$ cat my.csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,lunch"
2024-01-25,income,salary,3000000,월급,
```

- `cat > my.csv`: 입력받은 내용을 `my.csv` 에 씁니다. 같은 이름의 파일이 있으면 덮어씁니다.
- `<< 'EOF'`: 다음 줄부터 `EOF` 만 있는 줄까지를 입력으로 넘깁니다. `'EOF'` 처럼 따옴표로 감싸면 `"` 나 `$` 를 셸이 해석하지 않고 글자 그대로 씁니다.
- 마지막 `EOF` 는 줄 맨 앞에 혼자 있어야 합니다(앞에 공백이 있으면 끝으로 인식하지 않음).
- 문서에서 복사할 때 코드 블록 표시(```` ```csv ````)가 딸려 오지 않게 주의합니다. 첫 줄이 헤더가 아니면 `CSV 헤더에 필수 컬럼이 없습니다` 오류가 납니다.
- macOS 터미널은 기본이 UTF-8 이라 한글도 UTF-8 로 저장됩니다. 엑셀에서 만들 때는 **"CSV UTF-8(쉼표로 분리)"** 형식으로 저장합니다(일반 "CSV" 는 CP949 라 읽을 수 없음).

#### 3.9.3 import 하기 (CSV → 가계부)

`--from` 뒤에 CSV 파일 경로를 넣습니다. 경로는 명령을 실행하는 폴더(Basic2-1) 기준입니다.

| 파일 위치 | 명령 |
| --- | --- |
| Basic2-1 폴더 안 | `python -m budget_app import --from my.csv` |
| 바탕화면 | `python -m budget_app import --from ~/Desktop/my.csv` |
| 다운로드 폴더 | `python -m budget_app import --from ~/Downloads/my.csv` |

`--from ` 까지 입력한 뒤 Finder 에서 파일을 터미널 창으로 끌어다 놓으면 전체 경로가 자동으로 입력됩니다.

**① 저장소에 들어 있는 샘플 파일로 바로 해 보기** (`examples/sample.csv`, 2024년 1~2월 거래 10건)

파일을 따로 만들지 않아도 import 를 바로 확인할 수 있게 샘플 CSV 를 저장소에 넣어 두었습니다. 기본 카테고리(food, transport, rent, salary, etc)만 사용하므로 처음 실행한 상태에서 모든 행이 들어갑니다.

**입력/요청**

```bash
cat examples/sample.csv                     # 샘플 내용 확인
python -m budget_app import --from examples/sample.csv
python -m budget_app list --limit 5
python -m budget_app summary --month 2024-01
```

**출력/화면**

```text
$ cat examples/sample.csv
date,type,category,amount,memo,tags
2024-01-05,expense,rent,450000,1월 월세,fixed
2024-01-10,expense,transport,55000,교통카드 충전,
2024-01-15,expense,food,15000,점심 김밥,"meal,lunch"
2024-01-20,expense,food,32000,"마트, 과일","mart,fruit"
2024-01-25,income,salary,3000000,1월 월급,
2024-01-28,expense,etc,12000,생필품,
2024-02-05,expense,rent,450000,2월 월세,fixed
2024-02-12,expense,food,48000,친구 저녁,"meal,friend"
2024-02-18,expense,transport,1500,버스,
2024-02-25,income,salary,3000000,2월 월급,

$ python -m budget_app import --from examples/sample.csv
[초기화] 저장 폴더를 만들었습니다: data
[초기화] 기본 카테고리를 생성했습니다: food, transport, rent, salary, etc
[완료] imported=10, skipped=0

$ python -m budget_app list --limit 5
ID        | 날짜       | 타입    | 카테고리  |      금액 | 메모      | 태그
----------+------------+---------+-----------+-----------+-----------+------------
TX-000010 | 2024-02-25 | income  | salary    | 3,000,000 | 2월 월급  |
TX-000009 | 2024-02-18 | expense | transport |     1,500 | 버스      |
TX-000008 | 2024-02-12 | expense | food      |    48,000 | 친구 저녁 | meal,friend
TX-000007 | 2024-02-05 | expense | rent      |   450,000 | 2월 월세  | fixed
TX-000006 | 2024-01-28 | expense | etc       |    12,000 | 생필품    |

최신순 5건 표시 (--limit 5)

$ python -m budget_app summary --month 2024-01
=== 2024-01 월별 요약 ===
총 수입 : 3,000,000원
총 지출 :   564,000원
잔액    : 2,436,000원
예산: 미설정 (budget set --month YYYY-MM --amount 금액)

지출 TOP 3
1) rent       450,000원  (79.8%)
2) transport   55,000원  (9.8%)
3) food        47,000원  (8.3%)
```

**② 직접 만든 파일 가져오기** (3.9.2 에서 만든 `my.csv`)

**입력/요청**

```bash
python -m budget_app import --from my.csv
python -m budget_app list          # 가져온 거래 확인
```

**출력/화면**

```text
$ python -m budget_app import --from my.csv
[초기화] 저장 폴더를 만들었습니다: data
[초기화] 기본 카테고리를 생성했습니다: food, transport, rent, salary, etc
[완료] imported=2, skipped=0

$ python -m budget_app list
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모 | 태그
----------+------------+---------+----------+-----------+------+-----------
TX-000002 | 2024-01-25 | income  | salary   | 3,000,000 | 월급 |
TX-000001 | 2024-01-15 | expense | food     |    15,000 | 점심 | meal,lunch

최신순 2건 표시 (--limit 20)
```

**③ 잘못된 행이 섞인 파일 / 없는 파일** (3.1~3.8 데이터에 이어서 실행)

행마다 `add` 와 같은 검증을 합니다. 올바른 행만 등록하고(새 id 발급), 잘못된 행은 `n행: 사유` 를 보여 주고 건너뜁니다. 파일이 없으면 종료 코드 3 입니다.

**입력/요청**

```bash
cat import.csv                              # 7행 중 3행이 잘못된 파일
python -m budget_app import --from import.csv
python -m budget_app list --limit 4
python -m budget_app import --from nothing.csv
```

**출력/화면**

```text
$ cat import.csv
date,type,category,amount,memo,tags
2024-03-01,expense,food,12000,점심,meal
2024-03-02,expense,transport,1500,버스,
2024-03-05,expense,food,32000,"마트, 과일","mart,fruit"
2024-03-25,income,salary,3000000,3월 월급,
2024-02-30,expense,food,5000,,
2024-03-07,expense,shopping,50000,,
2024-03-08,expense,food,-300,,

$ python -m budget_app import --from import.csv
  [건너뜀] 6행: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD): '2024-02-30'
  [건너뜀] 7행: 등록되지 않은 카테고리 'shopping'
  [건너뜀] 8행: 금액은 0보다 커야 합니다: -300
[완료] imported=4, skipped=3
[힌트] 건너뛴 행은 위 사유를 고친 뒤 다시 import 하세요.

$ python -m budget_app list --limit 4
ID        | 날짜       | 타입    | 카테고리  |      금액 | 메모       | 태그
----------+------------+---------+-----------+-----------+------------+-----------
TX-000012 | 2024-03-25 | income  | salary    | 3,000,000 | 3월 월급   |
TX-000011 | 2024-03-05 | expense | food      |    32,000 | 마트, 과일 | mart,fruit
TX-000010 | 2024-03-02 | expense | transport |     1,500 | 버스       |
TX-000009 | 2024-03-01 | expense | food      |    12,000 | 점심       | meal

최신순 4건 표시 (--limit 4)

$ python -m budget_app import --from nothing.csv
[오류] 가져올 파일이 없습니다: nothing.csv
[힌트] --from 경로를 확인하세요.
$ echo $?
3
```

#### 3.9.4 export 하기 (가계부 → CSV)

`--out` 에 만들 파일 경로를 넣고, 기간 조건(`--month` 또는 `--from/--to`)을 **반드시** 함께 줍니다. `--month 2024-01` 은 `--from 2024-01-01 --to 2024-01-31` 과 같습니다. 검색 조건(`--category/--type/--q/--tag`)으로 더 좁힐 수도 있습니다.

만들어지는 파일은 항상 같은 형식입니다: 첫 줄 헤더 `date,type,category,amount,memo,tags`(순서 고정), 6개 컬럼 모두 기록, UTF-8, 날짜 오름차순, 쉼표가 든 값은 큰따옴표로 감쌈. 거래 id 는 기록하지 않습니다.

**입력/요청**

```bash
python -m budget_app export --out export.csv --month 2024-01
cat export.csv                              # 만들어진 파일 확인
python -m budget_app export --out all.csv   # 기간 조건 없음 → 오류
python -m budget_app export --out q1.csv --from 2024-01-01 --to 2024-03-31 --type expense   # 검색 조건도 사용 가능
```

**출력/화면**

```text
$ python -m budget_app export --out export.csv --month 2024-01
[완료] export.csv (5 records)

$ cat export.csv
date,type,category,amount,memo,tags
2024-01-05,expense,rent,150000,1월 월세,fixed
2024-01-12,expense,transport,25000,택시,late
2024-01-14,income,salary,3000000,1월 월급,
2024-01-15,expense,food,15000,점심 김밥,"meal,lunch"
2024-01-20,expense,food,30000,저녁 김치찌개,meal

$ python -m budget_app export --out all.csv
[오류] export 에는 기간 조건이 필요합니다.
[힌트] --month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD 를 지정하세요.
$ echo $?
1
```

#### 3.9.5 export → import 왕복

export 한 파일은 그대로 다시 import 할 수 있습니다. 단, import 는 중복을 검사하지 않고 행마다 새 id 를 발급하므로 **같은 저장 폴더로 다시 가져오면 거래가 두 번 들어갑니다.** 연습할 때는 `--data-dir` 로 다른 저장 폴더를 지정합니다.

**입력/요청**

```bash
python -m budget_app export --month 2024-01 --out backup.csv
cat backup.csv
python -m budget_app --data-dir test_data import --from backup.csv   # 다른 저장 폴더로 가져오기
python -m budget_app --data-dir test_data list
ls
```

**출력/화면**

```text
$ python -m budget_app export --month 2024-01 --out backup.csv
[완료] backup.csv (2 records)

$ cat backup.csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,lunch"
2024-01-25,income,salary,3000000,월급,

$ python -m budget_app --data-dir test_data import --from backup.csv
[초기화] 저장 폴더를 만들었습니다: test_data
[초기화] 기본 카테고리를 생성했습니다: food, transport, rent, salary, etc
[완료] imported=2, skipped=0

$ python -m budget_app --data-dir test_data list
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모 | 태그
----------+------------+---------+----------+-----------+------+-----------
TX-000002 | 2024-01-25 | income  | salary   | 3,000,000 | 월급 |
TX-000001 | 2024-01-15 | expense | food     |    15,000 | 점심 | meal,lunch

최신순 2건 표시 (--limit 20)

$ ls
backup.csv
data
my.csv
test_data
```

## 4. 데이터 저장

### 4.1 저장 파일 위치/형식

- 기본 폴더: `./data` (실행 위치 기준). `--data-dir <경로>` 로 변경.
- 포맷: **JSONL** (UTF-8, 한 줄 = JSON 객체 1개). 첫 실행 시 4개 파일을 자동 생성합니다.

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 내역 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `recurring.jsonl` | 반복 내역 규칙 (보너스) | `{"id": "RC-0001", "type": "income", "category": "salary", "amount": 3000000, "day": 25, "memo": "월급", "tags": [], "start": "2024-01", "end": null, "applied": ["2024-04"]}` |
| `app.log` | 실행 로그 (데코레이터가 기록) | `2024-01-15 12:00:00 INFO start cmd_list` |
| `backups/<타임스탬프>/` | `backup` 결과 | 위 4개 파일의 복사본 |

- **Transaction 필드**: `id`(`TX-` + 6자리, 유일), `type`(`income`/`expense`), `date`(YYYY-MM-DD), `amount`(양의 정수), `category`(등록된 카테고리), `memo`(선택), `tags`(선택, 문자열 배열)
- id 는 저장된 최대 번호 + 1 로 발급합니다.
- 손상된 줄은 경고(`[경고] transactions.jsonl:7 줄이 손상되어 건너뜁니다.`)를 출력하고 건너뜁니다. 프로그램은 멈추지 않습니다.
- **추가(add/import)** 는 파일 끝에 append, **수정/삭제/카테고리 대체/예산 설정/반복 내역 갱신** 은 임시 파일에 전체를 다시 쓴 뒤 `os.replace` 로 교체합니다. 쓰는 도중 오류가 나도 원본은 그대로 남습니다. 파일 중간을 바로 고칠 수 없어 이렇게 처리하는 이유는 [7.4 저장 원자성 강화](#74-저장-원자성-강화)에 있습니다.

### 4.2 재실행 후 데이터 유지 확인

명령 하나가 실행될 때마다 프로그램이 시작되고 끝납니다. 즉 **모든 명령 실행이 '종료 후 재실행'** 이고, 데이터는 메모리가 아니라 `data/` 폴더의 파일에만 있습니다. 아래는 빈 폴더에서 거래/카테고리/예산을 저장한 뒤, **매번 새 `python` 프로세스로 다시 실행**해 그대로 남아 있는지 확인한 실제 화면입니다.

| 데이터 | 저장 파일 | 저장하는 명령 | 재실행 후 확인 명령 |
| --- | --- | --- | --- |
| 거래 | `data/transactions.jsonl` | `add`, `import`, `update`, `delete`, `recurring apply` | `list`, `search`, `summary` |
| 카테고리 | `data/categories.jsonl` | `category add/remove` | `category list` |
| 예산 | `data/budgets.jsonl` | `budget set` | `budget show/list`, `summary` |
| 반복 내역 (보너스) | `data/recurring.jsonl` | `recurring add/remove/apply` | `recurring list` |

**입력/요청** ① 첫 실행: 데이터 저장

```bash
python -m budget_app category add cafe
python -m budget_app add
python -m budget_app budget set --month 2024-01 --amount 300000
```

**출력/화면**

```text
$ python -m budget_app category add cafe
[초기화] 저장 폴더를 만들었습니다: data
[초기화] 기본 카테고리를 생성했습니다: food, transport, rent, salary, etc
[저장 완료] category=cafe

$ python -m budget_app add
새 거래를 입력하세요. (Ctrl+C 로 취소)
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
  등록된 카테고리: food, transport, rent, salary, etc, cafe
카테고리: cafe
금액(양수): 4500
메모(선택): 라떼
태그(쉼표로 구분, 없으면 엔터): coffee
[저장 완료] id=TX-000001

$ python -m budget_app budget set --month 2024-01 --amount 300000
[저장 완료] 2024-01 예산 300,000원
```

**입력/요청** ② 프로그램을 다시 실행해 확인 (각 명령이 새 프로세스)

```bash
python -m budget_app list
python -m budget_app category list
python -m budget_app budget show --month 2024-01
python -m budget_app summary --month 2024-01
ls data
```

**출력/화면**

```text
$ python -m budget_app list
ID        | 날짜       | 타입    | 카테고리 |  금액 | 메모 | 태그
----------+------------+---------+----------+-------+------+-------
TX-000001 | 2024-01-15 | expense | cafe     | 4,500 | 라떼 | coffee

최신순 1건 표시 (--limit 20)

$ python -m budget_app category list
- food
- transport
- rent
- salary
- etc
- cafe

$ python -m budget_app budget show --month 2024-01
2024-01 예산: 300,000원

$ python -m budget_app summary --month 2024-01
=== 2024-01 월별 요약 ===
총 수입 :      0원
총 지출 :  4,500원
잔액    : -4,500원
예산: 300,000원 (사용률 1.5%)

지출 TOP 3
1) cafe  4,500원  (100.0%)

$ ls data
app.log
budgets.jsonl
categories.jsonl
recurring.jsonl
transactions.jsonl
```

같은 내용을 자동 테스트 `PersistenceTest` 로도 확인합니다(별도 프로세스로 저장 → 다시 실행해 조회).

### 4.3 저장 파일 내용

3장 실행 후 `data/` 폴더의 실제 파일입니다.

**입력/요청**

```bash
ls data
head -n 2 data/transactions.jsonl data/categories.jsonl data/budgets.jsonl data/recurring.jsonl
```

**출력/화면**

```text
$ ls data
app.log
budgets.jsonl
categories.jsonl
recurring.jsonl
transactions.jsonl

$ head -n 2 data/transactions.jsonl
{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심 김밥", "tags": ["meal", "lunch"]}
{"id": "TX-000002", "type": "income", "date": "2024-01-14", "amount": 3000000, "category": "salary", "memo": "1월 월급", "tags": []}

$ head -n 2 data/categories.jsonl
{"name": "food"}
{"name": "transport"}

$ head -n 2 data/budgets.jsonl
{"month": "2024-01", "amount": 500000}
{"month": "2024-02", "amount": 400000}

$ head -n 2 data/recurring.jsonl
{"id": "RC-0001", "type": "income", "category": "salary", "amount": 3000000, "day": 25, "memo": "월급", "tags": [], "start": "2024-01", "end": null, "applied": ["2024-04"]}
{"id": "RC-0002", "type": "expense", "category": "rent", "amount": 500000, "day": 31, "memo": "월세", "tags": ["fixed"], "start": "2024-03", "end": "2024-06", "applied": ["2024-04"]}
```

### 4.4 과제 필수 구성 확인

| 조건 | 충족 내용 |
| --- | --- |
| 데이터는 3개 이상 파일로 영구 저장 | `data/transactions.jsonl`, `data/categories.jsonl`, `data/budgets.jsonl` + 보너스 `data/recurring.jsonl` (JSONL 4개). 첫 실행 시 자동 생성, `--data-dir` 로 위치 변경 |
| 재실행 후에도 거래/카테고리/예산 유지 | [4.2 재실행 후 데이터 유지 확인](#42-재실행-후-데이터-유지-확인), 테스트 `PersistenceTest` |
| README 에 실행 방법 | [1. 실행 방법](#1-실행-방법) |
| README 에 저장 파일 위치/형식 | [4.1 저장 파일 위치/형식](#41-저장-파일-위치형식) |
| README 에 주요 명령 예시 | [2. 명령 요약](#2-명령-요약), [3. 기능별 상세](#3-기능별-상세) |
| README 에 import/export CSV 스키마 | [3.9.1 CSV 스키마](#391-csv-스키마) |

## 5. 종료 코드

| 코드 | 의미 |
| --- | --- |
| 0 | 정상 종료 (`--help` 포함) |
| 1 | 입력 검증 오류 / 기타 오류 |
| 2 | 명령·옵션 사용법 오류 (알 수 없는 명령, 잘못된 옵션 값) |
| 3 | 없는 데이터 (없는 id, 없는 카테고리, 없는 import 파일) |
| 4 | 파일 저장소 읽기/쓰기 오류 |
| 130 | 사용자가 Ctrl+C 로 취소 |

모든 오류는 스택트레이스 없이 `[오류] 원인` + `[힌트] 해결 방법` 형식으로 stderr 에 출력됩니다.

0 과 0 이 아닌 값의 구분은 셸의 표준 규칙이고, 1·2·130 은 관례, 3·4 는 이 프로그램이 정한 값입니다.

### 5.1 오류 상황별 종료 코드 (실제 실행 결과)

아래 상황을 모두 실제로 실행해 확인했습니다. 정상 실행은 0, 오류 상황은 모두 0 이 아닌 코드로 끝납니다.

| 상황 | 명령 | 종료 코드 |
| --- | --- | --- |
| 정상 실행 | `list` | **0** |
| 도움말 | `add --help` | **0** |
| 기간 조건 없이 export | `export --out x.csv` | 1 |
| 대화형 입력 중 입력 종료 (EOF) | `add` 실행 후 입력 없이 Ctrl+D | 1 |
| 시작일이 종료일보다 늦음 | `search --from 2024-02-01 --to 2024-01-01` | 1 |
| 잘못된 날짜 옵션 | `search --from 2024-13-01` | 2 |
| 음수 금액 옵션 | `budget set --month 2024-01 --amount -5` | 2 |
| 없는 명령 (오타) | `listt` | 2 |
| 숫자 자리에 글자 | `list --limit abc` | 2 |
| 없는 id 삭제 | `delete --id TX-999999` | 3 |
| 없는 id 수정 | `update --id TX-000001 --amount 1` | 3 |
| 없는 파일 import | `import --from nothing.csv` | 3 |
| 없는 카테고리 삭제 | `category remove food2` | 3 |
| 저장 파일을 읽을 수 없음 (`chmod 000 data/transactions.jsonl` 로 재현) | `list` | 4 |

같은 잘못된 날짜라도 **옵션 값 자체가 형식에 맞지 않으면** 명령 해석 단계(argparse)에서 걸려 2, **형식은 맞지만 날짜끼리 비교해서 틀리면** 검증 단계에서 걸려 1 이 됩니다.

### 5.2 종료 코드 확인하는 방법

명령을 실행한 **바로 다음에** `echo $?` 를 입력하면 방금 끝난 명령의 종료 코드가 나옵니다. 명령 뒤에 `; echo $?` 를 붙이면 한 줄로 확인할 수 있습니다.

**입력/요청**

```bash
python -m budget_app delete --id TX-999999; echo $?
python -m budget_app export --out x.csv; echo $?
python -m budget_app listt; echo $?
```

**출력/화면**

```text
$ python -m budget_app delete --id TX-999999; echo $?
[오류] 없는 데이터입니다: id=TX-999999
[힌트] list 또는 search 로 id 를 확인하세요.
3

$ python -m budget_app export --out x.csv; echo $?
[오류] export 에는 기간 조건이 필요합니다.
[힌트] --month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD 를 지정하세요.
1

$ python -m budget_app listt; echo $?
[오류] 잘못된 명령/옵션입니다: argument <command>: invalid choice: 'listt', maybe you meant 'list'? (choose from 'add', 'list', 'search', 'summary', 'budget', 'category', 'update', 'delete', 'import', 'export', 'recurring', 'backup')
[힌트] 'python -m budget_app --help' 로 사용법을 확인하세요.
2
```

화면 출력과 오류 메시지 없이 **종료 코드만** 보고 싶으면 `>/dev/null 2>&1` 을 붙입니다. `>/dev/null` 은 일반 출력(stdout)을, `2>&1` 은 오류 메시지(stderr)까지 같은 곳으로 보내 버립니다.

**입력/요청**

```bash
python -m budget_app category list >/dev/null 2>&1; echo $?
python -m budget_app add --help >/dev/null 2>&1; echo $?
python -m budget_app export --out x.csv >/dev/null 2>&1; echo $?
python -m budget_app search --from 2024-13-01 >/dev/null 2>&1; echo $?
python -m budget_app listt >/dev/null 2>&1; echo $?
python -m budget_app delete --id TX-999999 >/dev/null 2>&1; echo $?
python -m budget_app import --from nothing.csv >/dev/null 2>&1; echo $?
```

**출력/화면**

```text
$ python -m budget_app category list >/dev/null 2>&1; echo $?
0
$ python -m budget_app add --help >/dev/null 2>&1; echo $?
0
$ python -m budget_app export --out x.csv >/dev/null 2>&1; echo $?
1
$ python -m budget_app search --from 2024-13-01 >/dev/null 2>&1; echo $?
2
$ python -m budget_app listt >/dev/null 2>&1; echo $?
2
$ python -m budget_app delete --id TX-999999 >/dev/null 2>&1; echo $?
3
$ python -m budget_app import --from nothing.csv >/dev/null 2>&1; echo $?
3
```

- `echo $?` 는 **바로 직전 명령**의 결과만 보여 줍니다. 중간에 다른 명령(`ls` 등)을 실행하면 그 명령의 코드로 바뀝니다.
- macOS 는 `python` 대신 `python3` 로 실행합니다.
- 자동 테스트(`python -m unittest discover -s tests`)에서도 오류 상황의 종료 코드를 검사합니다.

## 6. 설계 설명

과제 문서 "3. 과제 목표"에서 스스로 설명할 수 있어야 하는 5가지와, 이 README 에서 설명한 위치입니다.

1. 파일 기반 저장(JSONL/CSV)으로 CRUD/검색/요약/입출력 구현 → [4.1 저장 파일 위치/형식](#41-저장-파일-위치형식)
2. 모델/저장소/서비스/CLI 계층의 책임 → [6.1 모듈 구조](#61-모듈-구조와-계층-책임)
3. `yield` 제너레이터로 대용량 파일을 스트리밍하는 이유와 동작 → [6.2](#62-제너레이터-스트리밍)
4. 데코레이터로 공통 관심사(로그/예외/시간) 분리 → [6.3](#63-데코레이터로-공통-관심사-분리)
5. 타입 힌트로 입출력 계약을 명확히 했을 때의 이점 → [6.4](#64-타입-힌트로-계약-명확화)

### 6.1 모듈 구조와 계층 책임

```
budget_app/
├── __main__.py    # python -m budget_app 진입점 (sys.exit(main()))
├── cli.py         # [CLI]    argparse, 대화형 입력, 명령 핸들러, 의존성 조립(App)
├── formatters.py  # [출력]   테이블/요약 문자열 생성 (한글 폭 정렬)
├── services.py    # [서비스] 비즈니스 규칙: 카테고리 확인, 사용 중 카테고리 처리, 요약 집계, CSV, 반복 내역, 백업
├── storage.py     # [저장소] JSONL 파일 I/O: 스트리밍 읽기, append, 원자적 재작성
├── models.py      # [모델]   Transaction, Budget, RecurringRule, TransactionFilter, MonthlySummary 등 (dataclass)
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

### 6.2 제너레이터 스트리밍

핵심은 **파일 전체를 리스트로 읽어 두지 않고, 한 줄씩 꺼내서 바로 다음 단계로 흘려보내는 것**입니다.

**구현: 단계별 파이프라인**

```text
transactions.jsonl
   │ 한 줄씩
   ▼
① JsonlFile.stream()                 줄 → dict              (storage.py)
   │ 하나씩
   ▼
② TransactionRepository.iter_all()   dict → Transaction     (storage.py)
   │ 하나씩
   ▼
③ LedgerService.iter_matching()      조건에 맞는 것만 통과    (services.py, search 만)
   │ 하나씩
   ▼
④ _newest_first()                    최신순 상위 N개만 남김   (services.py)
   │
   ▼
화면 출력                                                    (cli.py)
```

①②③ 은 모두 **제너레이터**라서 거래가 한 건씩 파이프를 타고 끝까지 흘러갑니다.

```python
# ① storage.py — JsonlFile.stream: 파일을 한 줄씩 읽어 dict 로 내보냄
def stream(self) -> Iterator[dict[str, Any]]:
    with self.path.open("r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):   # 파일 객체는 한 줄씩 읽음 (readlines() 아님)
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                _warn(f"{self.path.name}:{lineno} 줄이 손상되어 건너뜁니다.")
                continue
            yield data                                # 하나 내보내고 여기서 멈춤 → 다음 요청 때 이어서 실행

# ② storage.py — TransactionRepository.iter_all: dict 를 거래 객체로 바꿔 내보냄
def iter_all(self) -> Iterator[Transaction]:
    for record in self.file.stream():
        try:
            yield Transaction.from_record(record)
        except (KeyError, ValueError, TypeError):
            _warn(...)                                # 형식이 틀린 줄은 건너뜀

# ③ services.py — LedgerService.iter_matching: 조건에 맞는 것만 통과 (제너레이터 표현식)
def iter_matching(self, flt: TransactionFilter) -> Iterator[Transaction]:
    return (tx for tx in self.transactions.iter_all() if flt.matches(tx))

# ④ services.py — _newest_first: 최신순 상위 N개만 유지
def _newest_first(txs, limit):
    if limit is not None:
        return heapq.nlargest(limit, txs, key=lambda tx: tx.sort_key)
    return sorted(txs, key=lambda tx: tx.sort_key, reverse=True)
```

- `yield`: 값을 하나 내보내고 그 자리에서 **멈춥니다.** 다음 값을 요청받으면 멈춘 곳부터 이어서 실행합니다.
- `( ... for ... if ...)`: 제너레이터 표현식입니다. 리스트 `[ ... ]` 와 생김새는 같지만 결과를 모아 두지 않고 하나씩 만듭니다. `flt.matches(tx)` 가 날짜/카테고리/타입/키워드/태그 조건을 검사합니다.
- `heapq.nlargest(N, ...)`: 거래를 하나씩 받으면서 **지금까지 가장 최신인 N개만** 쥐고 있습니다. 더 최신 거래가 오면 가장 오래된 것을 빼고 넣습니다. `list` 의 기본값은 `--limit 20` 입니다.
- `sort_key` 는 `(날짜, id 번호)` 입니다. 같은 날짜면 나중에 등록한 거래가 앞에 옵니다.

**실제로 실행되는 순서**

단계별로 "전부 끝내고 다음 단계"가 아니라 **한 건씩 끝까지** 흘러갑니다.

```text
줄1 읽기 → 거래로 변환 → 조건 검사(통과) → 상위 N 에 넣기
줄2 읽기 → 거래로 변환 → 조건 검사(탈락) → 버림
줄3 읽기 → 거래로 변환 → 조건 검사(통과) → 상위 N 에 넣기
...
```

그래서 어느 순간에도 메모리에는 **"지금 처리 중인 한 줄 + 상위 N개"** 만 있습니다.

**왜 유리한가: 리스트 방식과 비교** (거래 100만 건, `list --limit 20`)

| | 리스트 방식 | 제너레이터 방식 (이 프로젝트) |
| --- | --- | --- |
| 코드 | `txs = [Transaction(...) for line in f.readlines()]` 후 전체 정렬 | `stream → iter_all → nlargest(20)` |
| 메모리 | 100만 건 전부 (파일 크기에 비례) | 처리 중인 1건 + 상위 20건 (**파일 크기와 무관**) |
| 정렬 | 100만 건 전체 정렬 | 20개짜리 힙만 유지 |

1. **메모리가 일정합니다.** 파일이 10배 커져도 `list` 가 쓰는 메모리는 거의 그대로입니다.
2. **걸러진 건 바로 버립니다.** search 에서 조건에 안 맞는 거래는 만들자마자 버려져 쌓이지 않습니다.
3. **단계를 이어 붙여 재사용합니다.** 읽기/변환/거르기/정렬이 각각 독립된 단계라 따로 고치기 쉽습니다. `summary`(한 번의 순회로 수입/지출/카테고리별 합계 동시 집계), `export`, `count_by_category` 도 같은 `iter_all()` 을 씁니다.
4. **수정/삭제도 스트리밍입니다.** `rewrite_each(transform)` 가 원본을 한 줄씩 읽으면서 임시 파일에 바로 씁니다([7.4](#74-저장-원자성-강화)).
5. **손상된 줄이 있어도 계속됩니다.** 깨진 줄만 `[경고]` 후 건너뛰고 나머지는 정상으로 읽습니다.

**한계**

- **파일은 끝까지 한 번 읽어야 합니다.** 파일에는 입력한 순서대로 저장되고 날짜를 거꾸로 입력할 수도 있으므로, "가장 최신 20건"을 알려면 전부 한 번은 봐야 합니다. 제너레이터가 줄여 주는 것은 **읽는 시간이 아니라 메모리**입니다.
- **`search` 에 `--limit` 이 없으면**(기본값: 전체) 정렬을 위해 조건에 맞는 거래를 모두 모읍니다. 그래도 파일 전체가 아니라 **조건에 맞는 것만** 메모리에 올라갑니다. 결과가 많을 것 같으면 `--limit` 을 줍니다. `export` 도 날짜순으로 쓰기 위해 같은 방식을 씁니다.

### 6.3 데코레이터로 공통 관심사 분리

| 데코레이터 | 적용 위치 | 역할 |
| --- | --- | --- |
| `@handle_errors` | `cli.main` | `AppError` → `[오류]/[힌트]` 출력 + 종료 코드, Ctrl+C → 130, 예상 못한 예외도 스택트레이스 없이 요약 (상세는 app.log) |
| `@log_execution` | 모든 `cmd_*` 핸들러 | 명령 시작/성공/실패를 `app.log` 에 기록 |
| `@measure_time` | `LedgerService.latest/search`, `ReportService.monthly_summary`, `CsvService.import_csv/export_csv`, `RecurringService.apply` | 실행 시간(ms)을 로그로 기록 (`--verbose` 면 화면에도) |

이렇게 나누면 핸들러는 try/except 나 로그 코드 없이 "할 일"만 담습니다. 오류 출력 형식을 바꾸고 싶을 때도 데코레이터 한 곳만 고치면 됩니다.

### 6.4 타입 힌트로 계약 명확화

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

## 7. 보너스 과제 상세

보너스 과제 4개를 모두 구현했습니다. 아래 표에서 요약을 보고, 각 항목에서 상세 설명·핵심 코드·실행 화면을 확인할 수 있습니다.

| 보너스 | 구현 요약 | 배움 포인트 | 구현 위치 |
| --- | --- | --- | --- |
| ✅ [7.1 백업 기능](#71-백업-기능) | `backup` → `data/backups/YYYYMMDD-HHMMSS/` 에 데이터 파일 4개 복사, 그대로 복사해 복구 | 파일 처리 + 운영 안전장치(복구 가능성) | `services.BackupService` |
| ✅ [7.2 반복 내역 기능](#72-반복-내역-기능) | `recurring add/list/remove/apply` — 규칙 등록 후 특정 월 거래 자동 생성, 말일 보정·기간·중복 방지 | 규칙 기반 데이터 생성 + 예외 처리 | `models.RecurringRule`, `storage.RecurringStore`, `services.RecurringService` |
| ✅ [7.3 출력 포맷 테이블 정렬](#73-출력-포맷-테이블-정렬) | 한글(2칸 폭)까지 고려한 열 정렬, 금액 오른쪽 정렬 | 콘솔 UX + 포맷터 분리 | `formatters.py` |
| ✅ [7.4 저장 원자성 강화](#74-저장-원자성-강화) | 임시 파일 + `fsync` + `os.replace`, 실패 시 원본 보존 | 파일 기반 트랜잭션/원자성 사고 | `storage.atomic_write_lines`, `rewrite_each` |

### 7.1 백업 기능

**목표**: 실수로 지우거나 파일이 망가져도 되돌릴 수 있게, 실행 시점의 데이터 파일 전체를 복사해 둡니다.

**동작 방식**

- `backup` 을 실행하면 `data/backups/<YYYYMMDD-HHMMSS>/` 폴더를 만들고 데이터 파일 4개(`transactions`, `categories`, `budgets`, `recurring`)를 복사합니다.
- 백업마다 폴더를 따로 두므로 백업끼리 덮어쓰지 않습니다. 같은 초에 두 번 실행하면 `-1`, `-2` 를 붙여 새 폴더를 만듭니다.
- `shutil.copy2` 로 복사해 수정 시각 같은 메타데이터도 함께 보존합니다(언제 상태인지 확인 가능).
- 복사 중 디스크/권한 오류는 `StorageError` 로 바꿔 `[오류]` + `[힌트]` 로 안내합니다. 원본 데이터는 건드리지 않습니다.
- **복구**는 백업 폴더의 파일을 `data/` 로 다시 복사하면 됩니다. 형식이 같은 JSONL 이라 별도 변환이 필요 없습니다.

**핵심 코드**

```python
# budget_app/services.py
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
```

**입력/요청**

```bash
python -m budget_app backup                       # 백업 생성
ls data/backups/<타임스탬프>                      # 백업 내용 확인
python -m budget_app delete --id TX-000014        # (실수로 삭제했다고 가정)
cp data/backups/<타임스탬프>/*.jsonl data/        # 백업으로 복구
```

**출력/화면**

```text
$ python -m budget_app backup
[백업 완료] data/backups/20270102-215316 (transactions.jsonl, categories.jsonl, budgets.jsonl, recurring.jsonl)

$ ls data/backups/20270102-215316
budgets.jsonl
categories.jsonl
recurring.jsonl
transactions.jsonl

$ python -m budget_app delete --id TX-000014
[삭제 완료] TX-000014 | 2024-04-30 | expense | rent | 500,000 | 월세 | fixed

$ python -m budget_app list --limit 2
ID        | 날짜       | 타입   | 카테고리 |      금액 | 메모     | 태그
----------+------------+--------+----------+-----------+----------+-----
TX-000013 | 2024-04-25 | income | salary   | 3,000,000 | 월급     |
TX-000012 | 2024-03-25 | income | salary   | 3,000,000 | 3월 월급 |

최신순 2건 표시 (--limit 2)

$ cp data/backups/20270102-215316/*.jsonl data/

$ python -m budget_app list --limit 2
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모 | 태그
----------+------------+---------+----------+-----------+------+------
TX-000014 | 2024-04-30 | expense | rent     |   500,000 | 월세 | fixed
TX-000013 | 2024-04-25 | income  | salary   | 3,000,000 | 월급 |

최신순 2건 표시 (--limit 2)
```

삭제했던 `TX-000014` 가 복구 후 다시 나타납니다.

### 7.2 반복 내역 기능

**목표**: 월급·월세처럼 매달 반복되는 내역을 **규칙**으로 한 번 등록해 두고, 원하는 달에 거래를 자동으로 만듭니다.

**데이터 모델** (`data/recurring.jsonl`, 한 줄 = 규칙 1개)

| 필드 | 설명 |
| --- | --- |
| `id` | `RC-0001` 형식, 유일 |
| `type`, `category`, `amount`, `memo`, `tags` | 생성될 거래의 값 (거래와 같은 검증) |
| `day` | 매월 며칠(1~31) |
| `start`, `end` | 적용 기간(YYYY-MM). `null` 이면 제한 없음 |
| `applied` | 이미 거래를 생성한 달 목록 → **중복 생성 방지** |

**생성 규칙과 예외 처리**

| 상황 | 처리 |
| --- | --- |
| 그 달에 없는 날짜 (예: 31일 규칙의 4월, 2월) | 그 달의 **말일**로 맞춤 (`calendar.monthrange`) → 4/30, 2/29(윤년) |
| 기간(`start`~`end`) 밖의 달 | 생성 대상에서 제외 |
| 같은 달에 `apply` 를 다시 실행 | `applied` 에 기록된 달이면 `[건너뜀] 이미 적용` (중복 없음) |
| 규칙의 카테고리가 삭제됨 | 거래를 만들지 않고 `[건너뜀] 등록되지 않은 카테고리` |
| 규칙이 쓰는 카테고리를 `category remove` | 거래와 똑같이 **삭제를 막고**, `--replace` 시 규칙의 카테고리도 함께 변경 |
| 등록 시 잘못된 값 (일 40, 시작 월 > 종료 월 등) | `[오류]` + `[힌트]` 후 재입력 |
| 없는 규칙 id 삭제 | `[오류] 없는 반복 내역` (종료 코드 3) |

`apply` 는 생성할 거래를 먼저 모두 만든 뒤 `transactions.jsonl` 에 한 번에 추가하고, 이어서 규칙의 `applied` 를 원자적으로 갱신합니다. **한계**: 두 단계는 각각 원자적이지만 두 단계 사이에 강제 종료되면 `applied` 가 기록되지 않아, 다음 `apply` 때 그 달 거래가 한 번 더 생길 수 있습니다. 이 경우 `search` 로 확인해 `delete` 하면 됩니다.

**핵심 코드**

```python
# budget_app/models.py — RecurringRule.active_in
    def active_in(self, month: str) -> bool:
        return (self.start is None or self.start <= month) and (self.end is None or month <= self.end)

# budget_app/models.py — RecurringRule.date_for
    def date_for(self, month: str) -> str:
        year, mon = (int(x) for x in month.split("-"))
        last_day = calendar.monthrange(year, mon)[1]
        return f"{month}-{min(self.day, last_day):02d}"

# budget_app/services.py — RecurringService.apply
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
```

**입력/요청**

```bash
python -m budget_app recurring add                    # 타입 → 카테고리 → 금액 → 매월 며칠 → 메모 → 태그 → 시작 월 → 종료 월
python -m budget_app recurring list
python -m budget_app recurring apply --month 2024-04    # 해당 월 거래 자동 생성 (다시 실행해도 중복 없음)
python -m budget_app recurring remove --id RC-0001
```

**출력/화면**

```text
$ python -m budget_app recurring add
반복 내역을 입력하세요. (Ctrl+C 로 취소)
타입(income/expense): income
  등록된 카테고리: food, transport, rent, salary, etc
카테고리: salary
금액(양수): 3000000
매월 며칠(1-31, 짧은 달은 말일): 25
메모(선택): 월급
태그(쉼표로 구분, 없으면 엔터): 
시작 월(YYYY-MM, 없으면 엔터): 2024-01
종료 월(YYYY-MM, 없으면 엔터): 
[저장 완료] id=RC-0001 (매월 25일 income salary 3,000,000원)

$ python -m budget_app recurring add
반복 내역을 입력하세요. (Ctrl+C 로 취소)
타입(income/expense): expense
  등록된 카테고리: food, transport, rent, salary, etc
카테고리: rent
금액(양수): 500000
매월 며칠(1-31, 짧은 달은 말일): 40
[오류] 날짜(일)는 1~31 사이여야 합니다: 40
[힌트] 말일로 하려면 31 을 입력하세요(짧은 달은 자동으로 말일).
매월 며칠(1-31, 짧은 달은 말일): 31
메모(선택): 월세
태그(쉼표로 구분, 없으면 엔터): fixed
시작 월(YYYY-MM, 없으면 엔터): 2024-03
종료 월(YYYY-MM, 없으면 엔터): 2024-01
[오류] 기간이 올바르지 않습니다: 2024-03 > 2024-01
[힌트] 시작 월이 종료 월보다 이전이어야 합니다.
종료 월(YYYY-MM, 없으면 엔터): 2024-06
[저장 완료] id=RC-0002 (매월 31일 expense rent 500,000원)

$ python -m budget_app recurring list
ID      | 타입    | 카테고리 |      금액 | 매월 | 기간              | 메모 | 적용된 달
--------+---------+----------+-----------+------+-------------------+------+----------
RC-0001 | income  | salary   | 3,000,000 | 25일 | 2024-01 ~ 계속    | 월급 | -
RC-0002 | expense | rent     |   500,000 | 31일 | 2024-03 ~ 2024-06 | 월세 | -

$ python -m budget_app recurring apply --month 2024-04
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모 | 태그
----------+------------+---------+----------+-----------+------+------
TX-000013 | 2024-04-25 | income  | salary   | 3,000,000 | 월급 |
TX-000014 | 2024-04-30 | expense | rent     |   500,000 | 월세 | fixed
[완료] 2024-04 반복 내역 적용: created=2, skipped=0

$ python -m budget_app recurring apply --month 2024-04
  [건너뜀] RC-0001: 이미 2024-04 에 적용되었습니다.
  [건너뜀] RC-0002: 이미 2024-04 에 적용되었습니다.
[완료] 2024-04 반복 내역 적용: created=0, skipped=2

$ python -m budget_app recurring list
ID      | 타입    | 카테고리 |      금액 | 매월 | 기간              | 메모 | 적용된 달
--------+---------+----------+-----------+------+-------------------+------+----------
RC-0001 | income  | salary   | 3,000,000 | 25일 | 2024-01 ~ 계속    | 월급 | 2024-04
RC-0002 | expense | rent     |   500,000 | 31일 | 2024-03 ~ 2024-06 | 월세 | 2024-04

$ python -m budget_app search --from 2024-04-01 --to 2024-04-30
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모 | 태그
----------+------------+---------+----------+-----------+------+------
TX-000014 | 2024-04-30 | expense | rent     |   500,000 | 월세 | fixed
TX-000013 | 2024-04-25 | income  | salary   | 3,000,000 | 월급 |

검색 결과 2건 (최신순)

$ python -m budget_app recurring remove --id RC-0099
[오류] 없는 반복 내역입니다: id=RC-0099
[힌트] recurring list 로 id 를 확인하세요.
$ echo $?
3
```

31일 규칙인 월세가 4월에는 `2024-04-30` 으로 생성되고, 두 번째 `apply` 는 아무것도 만들지 않습니다.

### 7.3 출력 포맷 테이블 정렬

**문제**: `str.ljust()` 나 `f"{s:<10}"` 은 **글자 수**로 폭을 맞춥니다. 그런데 터미널에서 한글은 한 글자가 **두 칸**을 차지해서, 한글이 섞이면 열이 어긋납니다.

**해결**: 외부 라이브러리 없이 표준 라이브러리 `unicodedata.east_asian_width()` 로 문자마다 화면 폭(전각 `W`/`F` = 2칸, 나머지 1칸)을 계산하고, 그 폭으로 공백을 채웁니다.

- `display_width()`: 문자열의 화면 폭 계산
- `pad()`: 화면 폭 기준 왼쪽/오른쪽 정렬 (금액은 오른쪽 정렬)
- `truncate()`: 긴 메모를 화면 폭 기준으로 자르고 `…` 표시
- `format_table()`: 열마다 최대 폭을 구해 헤더/구분선/행을 맞춤

**포맷터 분리**: 출력 문자열 만들기는 `formatters.py` 에만 있습니다. 서비스는 `Transaction`/`MonthlySummary` 같은 데이터만 돌려주고, CLI 가 포맷터로 문자열을 만들어 출력합니다. 그래서 표 모양을 바꿔도 비즈니스 로직은 바뀌지 않고, 포맷터만 따로 테스트할 수 있습니다.

**핵심 코드**

```python
# budget_app/formatters.py
def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)

# budget_app/formatters.py
def pad(text: str, width: int, align: str = "<") -> str:
    gap = max(width - display_width(text), 0)
    return " " * gap + text if align == ">" else text + " " * gap

# budget_app/formatters.py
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
```

**비교 — 입력/요청** (`examples/align_demo.py`, 실행: `python -m examples.align_demo`)

```python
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
```

**비교 — 출력/화면**

```text
$ python -m examples.align_demo
[1] str.ljust 로 맞춘 경우 (글자 수 기준)
ID        | 카테고리 | 메모     
TX-000001 | food | 점심 김밥  
TX-000005 | food | 저녁 김치찌개
TX-000006 | cafe | latte  

[2] formatters.format_table 로 맞춘 경우 (화면 폭 기준)
ID        | 카테고리 | 메모
----------+----------+--------------
TX-000001 | food     | 점심 김밥
TX-000005 | food     | 저녁 김치찌개
TX-000006 | cafe     | latte

$ python -m budget_app list --limit 4
ID        | 날짜       | 타입    | 카테고리 |      금액 | 메모       | 태그
----------+------------+---------+----------+-----------+------------+-----------
TX-000014 | 2024-04-30 | expense | rent     |   500,000 | 월세       | fixed
TX-000013 | 2024-04-25 | income  | salary   | 3,000,000 | 월급       |
TX-000012 | 2024-03-25 | income  | salary   | 3,000,000 | 3월 월급   |
TX-000011 | 2024-03-05 | expense | food     |    32,000 | 마트, 과일 | mart,fruit

최신순 4건 표시 (--limit 4)
```

> GitHub 웹 화면은 글꼴에 따라 한글 폭이 정확히 2칸이 아닐 수 있어 약간 어긋나 보일 수 있습니다. 터미널에서 실행하면 정확히 맞습니다.

### 7.4 저장 원자성 강화

**배경: 파일은 중간을 바꾸거나 지울 수 없다**

파일은 글자가 처음부터 끝까지 한 줄로 이어진 덩어리입니다. JSON 뿐 아니라 텍스트 파일은 거의 다 그렇습니다.

- **끝에 붙이기(append)** 는 뒤에 이어 쓰기만 하면 되므로 쉽습니다.
- **중간을 바꾸거나 지우기** 는 길이가 달라지면 뒤쪽 내용을 전부 밀거나 당겨야 합니다. 예를 들어 금액 `15000` 을 `150000` 으로 바꾸면 한 글자가 늘어납니다. 파일에는 '중간에 끼워 넣기/잘라 내기' 기능이 없으므로 결국 그 뒤를 전부 다시 써야 합니다. (같은 길이로 덮어쓰기는 가능하지만 메모·금액 길이가 바뀌면 쓸 수 없어 사용하지 않습니다.)

그래서 update/delete 는 **원본을 한 줄씩 읽으면서 새(임시) 파일에 복사하고, 바꿀 줄은 바꿔서 쓰고, 지울 줄은 빼고 쓴 뒤, 새 파일을 디스크에 확정하고 원본과 바꿔치기** 합니다.

```text
원본 파일                          새(임시) 파일
TX-000001 점심 15000   ──복사──▶   TX-000001 점심 15000
TX-000002 택시 20000   ──수정──▶   TX-000002 택시 25000     ← update
TX-000003 라떼  4500   ──건너뜀─▶  (안 씀)                  ← delete
TX-000004 월세 150000  ──복사──▶   TX-000004 월세 150000
                                        │
                        디스크에 확정(fsync) 후
                        os.replace 로 원본과 바꿔치기
```

코드에서는 update 와 delete 를 모두 **'한 줄씩 바꾸기(transform)'** 로 표현합니다. 바꾼 거래를 돌려주면 그 줄이 바뀌고, `None` 을 돌려주면 그 줄이 빠집니다.

```python
# budget_app/storage.py — TransactionRepository (요약: 없는 id 확인·타입 힌트 생략)
def replace(self, updated):   # update: id 가 같은 줄만 새 내용으로
    self.rewrite_each(lambda tx: updated if tx.id == updated.id else tx)

def delete(self, tx_id):      # delete: id 가 같은 줄은 None → 쓰지 않음
    self.rewrite_each(lambda tx: None if tx.id == tx_id else tx)
```

**JSON 이 아니라 JSONL 을 쓴 이유**

| 형식 | 모양 | 추가(add) | 수정/삭제 | 읽기 |
| --- | --- | --- | --- | --- |
| JSON | 파일 전체가 `[ {...}, {...} ]` 한 덩어리 | 끝의 `]` 를 고쳐야 해서 **전체를 다시 씀** | 전체를 다시 씀 | 전체를 한 번에 메모리에 올려야 함 |
| **JSONL** (JSON Lines) | 한 줄에 JSON 하나 | **끝에 한 줄만 붙임** | 전체를 다시 씀 (위 방식) | **한 줄씩 차례로** 읽음 (제너레이터 스트리밍) |

가장 자주 하는 add/import 는 붙이기만으로 빠르고 안전하게, 드문 update/delete 는 '새 파일에 복사하면서 고친 뒤 바꿔치기' 로 처리합니다. 또 한 줄이 깨져도 그 줄만 `[경고]` 후 건너뛰고 나머지는 읽을 수 있습니다.

**문제**: 파일을 `open(..., "w")` 로 열어 바로 다시 쓰면, 쓰는 도중 오류·강제 종료·전원 차단이 나는 순간 **원본은 이미 비워졌고 새 내용은 반만 쓰인** 상태가 됩니다. 가계부 데이터가 통째로 사라질 수 있습니다.

**해결**: 수정/삭제처럼 파일을 다시 써야 하는 작업은 모두 아래 순서를 따릅니다.

1. **같은 폴더**에 임시 파일 생성 (`tempfile.mkstemp`) — 같은 파일 시스템이어야 교체가 원자적입니다.
2. 새 내용을 임시 파일에 모두 씀 — 원본을 스트리밍으로 읽으면서 바로 씁니다(전체를 메모리에 올리지 않음).
3. `flush()` + `os.fsync()` — 운영체제 버퍼가 아니라 실제 디스크까지 내려가게 합니다.
4. `os.replace(임시, 원본)` — 이름 바꾸기 한 번으로 교체. 다른 프로그램은 **옛 파일 전체 아니면 새 파일 전체**만 보게 됩니다(중간 상태 없음).
5. 도중에 예외가 나면 임시 파일만 지우고 다시 던집니다 → **원본은 그대로**.

**왜 `flush` 와 `fsync` 가 필요한가: 버퍼**

`write()` 를 해도 내용이 바로 디스크에 저장되지 않습니다. 디스크에 직접 쓰는 것은 메모리보다 훨씬 느리기 때문에, 중간에 임시 보관함(버퍼)을 두 번 거쳐 모았다가 한꺼번에 내려보냅니다.

```text
tmp.write()  →  [파이썬 버퍼]  →  [운영체제 버퍼]  →  [디스크]
                  flush() 로 밀어냄   fsync() 로 밀어냄
```

편지를 한 장 쓸 때마다 우체국에 가지 않고, 책상 위 상자(파이썬 버퍼)에 모았다가 우체통(운영체제 버퍼)에 넣고, 우체부가 모아서 배달(디스크 기록)하는 것과 같습니다. 거래 10,000건을 쓰면 `write` 는 10,000번이지만 실제 디스크 기록은 몇 번만 일어납니다.

| 버퍼 | 관리 주체 | 줄여 주는 것 |
| --- | --- | --- |
| 파이썬 버퍼 | 파이썬 프로그램 | 운영체제를 부르는 횟수 (수 KB 씩 모아서 한 번에 넘김) |
| 운영체제 버퍼 | macOS 등 운영체제 | 디스크에 실제로 쓰는 횟수 (여러 프로그램의 쓰기를 모아서 기록, 방금 쓴 내용은 메모리에서 바로 읽음) |

대신 **버퍼에 있는 동안은 아직 저장된 것이 아닙니다.**

| 이런 일이 생기면 | 사라지는 것 | 막는 방법 |
| --- | --- | --- |
| 프로그램이 죽음 (오류, 강제 종료) | 파이썬 버퍼의 내용 | `flush()` — 파이썬 버퍼 → 운영체제 |
| 컴퓨터가 꺼짐 (전원 차단, 운영체제 멈춤) | 운영체제 버퍼의 내용까지 | `os.fsync()` — 운영체제 버퍼 → 디스크 |

그래서 **'여기까지는 반드시 저장돼 있어야 한다'는 순간, 즉 바꿔치기 직전에만** 직접 밀어냅니다.

```python
for line in lines:
    tmp.write(line)          # 쓰는 동안은 버퍼 덕분에 빠르게
tmp.flush()                  # 다 쓴 뒤 한 번만 밀어내기
os.fsync(tmp.fileno())       # 디스크 기록을 확인하고
os.replace(tmp_name, path)   # 그다음에 원본과 바꿔치기
```

- **fsync 없이 바꿔치기를 먼저 하면**: 이름은 새 파일로 바뀌었는데 내용은 아직 운영체제 버퍼에만 있을 수 있습니다. 그 순간 전원이 나가면 원본은 이미 사라졌고 새 파일은 비어 있을 수 있습니다.
- **줄마다 fsync 하지 않는 이유**: `fsync` 는 디스크가 기록을 마칠 때까지 기다려서 느립니다. 줄마다 하면 버퍼를 둔 의미가 없어지므로, 다 쓴 뒤 **한 번만** 합니다.
- add/import(파일 끝에 붙이기)도 같은 방식으로, 붙인 뒤 한 번 `flush` + `fsync` 합니다.

**적용 범위**

| 작업 | 방식 |
| --- | --- |
| `update`, `delete`, `category remove --replace`, `budget set`, `recurring remove/apply` | 임시 파일 + `os.replace` (원자적 교체) |
| `export` (CSV 생성) | 임시 파일 + `os.replace` (중간에 실패해도 반쯤 쓰인 CSV 가 남지 않음) |
| `add`, `import`, `category add`, `recurring add` | 파일 끝에 append 후 `flush` + `fsync` (기존 줄은 건드리지 않음) |

**핵심 코드**

```python
# budget_app/storage.py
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

# budget_app/storage.py — TransactionRepository.rewrite_each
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
```

**검증 — 입력/요청** (`examples/atomic_demo.py`: 거래 파일을 다시 쓰는 도중 강제로 오류를 냄, 실행: `python -m examples.atomic_demo`)

```python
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
```

**검증 — 출력/화면**

```text
$ python -m examples.atomic_demo
재작성 전 거래 수: 13
재작성 실패: 쓰기 도중 오류 발생(강제)
원본 파일이 그대로인가? True
남은 임시 파일: []
재작성 후 거래 수: 13
```

같은 내용을 자동 테스트 `RepositoryTest.test_failed_rewrite_keeps_original_file` 로도 확인합니다.

## 8. 테스트

`tests/test_budget_app.py` (unittest, 27개)

| 분류 | 확인 내용 |
| --- | --- |
| 입력 검증 | 날짜/월/금액/타입/태그 파싱과 잘못된 값 |
| 기본 기능 | 첫 실행 초기화(파일 생성·기본 카테고리), 대화형 재입력, 최신순/limit, 검색 조건, 요약 + 예산 경고, 데이터 없는 달 |
| 수정/삭제 | update/delete 와 없는 id, 사용 중 카테고리 삭제 차단과 `--replace` |
| CSV | export → import 왕복(쉼표 포함 값), 샘플 CSV(`examples/sample.csv`) 전체 import, 잘못된 행 skip, 기간 조건 필수 |
| 오류 처리 | 종료 코드, 스택트레이스 미출력, `--help` 종료 코드 0 |
| 재실행 후 유지 | `PersistenceTest`: **별도 python 프로세스**로 저장 → 다시 실행해 거래/카테고리/예산 확인 |
| 보너스 | 백업, 반복 내역(검증·말일 보정·중복 방지·기간·카테고리 보호), 손상된 줄 건너뛰기, **재작성 중 오류 시 원본 보존** |

```bash
python -m unittest discover -s tests -v
```
