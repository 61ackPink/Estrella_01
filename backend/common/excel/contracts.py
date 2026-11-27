"""
-*- coding: utf-8 -*-
@File  : contracts.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : Excel 公共文件限制与工作簿契约
"""

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ExcelFileLimits:
    """限制 xlsx 压缩包和数据区的最大规模。"""

    max_file_size: int
    max_uncompressed_size: int
    max_archive_members: int
    max_data_rows: int


@dataclass(frozen=True)
class ExcelWorkbookContract:
    """描述一个业务模块可配置的稳定工作簿契约。"""

    sheet_names: tuple[str, ...]
    data_sheet_name: str
    metadata_sheet_name: str
    field_codes: tuple[str, ...]
    expected_metadata: Mapping[str, object]
    allowed_template_types: frozenset[str]
    template_type_key: str = "template_type"


@dataclass(frozen=True)
class ExcelWorkbookInfo:
    """返回通过契约校验后的工作簿元数据。"""

    template_type: str
    metadata: Mapping[str, object]
