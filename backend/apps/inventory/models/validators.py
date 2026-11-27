"""
-*- coding: utf-8 -*-
@File  : validators.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 校验库存编码和国家代码
"""

from django.core.validators import RegexValidator


code_validator = RegexValidator(
    regex=r"\A[a-z][a-z0-9_]*\Z",
    message="编码必须以小写字母开头，且只包含小写字母、数字和下划线。",
)
country_code_validator = RegexValidator(
    regex=r"\A[A-Z]{2}\Z",
    message="国家代码必须是两个大写英文字母。",
)
