"""애플리케이션 공통 예외.

모든 예외는 '원인(message)'과 '해결 힌트(hint)'를 함께 가진다.
CLI 계층은 스택트레이스 대신 이 두 값만 사용자에게 보여 준다.
"""

from __future__ import annotations


class AppError(Exception):
    """사용자에게 보여 줄 수 있는 오류의 기본 클래스."""

    exit_code: int = 1

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message: str = message
        self.hint: str = hint


class ValidationError(AppError):
    """입력값 검증 실패 (날짜/금액/타입/카테고리 등)."""

    exit_code = 1


class NotFoundError(AppError):
    """요청한 데이터(id, 카테고리, 예산 등)가 존재하지 않음."""

    exit_code = 3


class StorageError(AppError):
    """파일 읽기/쓰기 실패."""

    exit_code = 4
