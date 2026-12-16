"""공통 관심사 데코레이터.

- handle_errors : 예외 → '[오류] 원인 / [힌트] 해결 방법' 출력 + 종료 코드 변환
- log_execution : 명령 실행 시작/성공/실패를 로그 파일에 기록
- measure_time  : 실행 시간을 측정해 로그에 기록 (--verbose 면 화면에도 표시)

비즈니스 로직(서비스)과 CLI 핸들러는 이런 부가 기능을 몰라도 된다.
"""

from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from .errors import AppError

P = ParamSpec("P")
R = TypeVar("R")

logger = logging.getLogger("budget_app")

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_INTERRUPTED = 130


def print_error(message: str, hint: str = "") -> None:
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외를 사용자 메시지와 종료 코드로 바꾼다. 스택트레이스는 출력하지 않는다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as e:
            print_error(e.message, e.hint)
            return e.exit_code
        except KeyboardInterrupt:
            print("\n[중단] 사용자가 작업을 취소했습니다.", file=sys.stderr)
            return EXIT_INTERRUPTED
        except Exception as e:  # 예상하지 못한 오류도 스택트레이스 대신 요약만
            logger.exception("unexpected error")
            print_error(
                f"예상하지 못한 오류가 발생했습니다: {type(e).__name__}: {e}",
                "data 폴더의 app.log 에 상세 내용이 기록되었습니다. 문제가 반복되면 backup 후 데이터 파일을 확인하세요.",
            )
            return EXIT_UNEXPECTED

    return wrapper


def log_execution(func: Callable[P, R]) -> Callable[P, R]:
    """함수 실행 시작/종료/실패를 로그로 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        name = func.__name__
        logger.info("start %s", name)
        try:
            result = func(*args, **kwargs)
        except AppError as e:
            logger.warning("fail  %s: %s", name, e.message)
            raise
        except BaseException as e:
            logger.error("error %s: %s", name, type(e).__name__)
            raise
        logger.info("done  %s -> %r", name, result)
        return result

    return wrapper


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """실행 시간(ms)을 DEBUG 레벨 로그로 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.debug("%s took %.2f ms", func.__qualname__, elapsed_ms)

    return wrapper
