"""
-*- coding: utf-8 -*-
@File  : integrity.py
@Author: 61ackPink
@Time  : 2026/11/18
@Desc  : 安全识别数据库唯一约束冲突
"""

from django.db import connection


def is_unique_constraint_violation(exc):
    """只识别当前数据库明确报告的唯一约束冲突。"""
    causes = [exc]
    if exc.__cause__ is not None:
        causes.append(exc.__cause__)

    if connection.vendor == "postgresql":
        return any(
            getattr(cause, "pgcode", None) == "23505"
            for cause in causes
        )

    for cause in causes:
        args = getattr(cause, "args", ())
        error_code = args[0] if args else None
        error_text = " ".join(str(value) for value in args).lower()

        if connection.vendor == "mysql" and error_code == 1062:
            return True

        if (
            connection.vendor == "sqlite"
            and "unique constraint failed" in error_text
        ):
            return True

    return False
