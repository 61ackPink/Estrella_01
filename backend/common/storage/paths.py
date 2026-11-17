"""
-*- coding: utf-8 -*-
@File  : paths.py
@Author: 61ackPink
@Time  : 2026/11/17
@Desc  : 文件对象键生成工具
"""

from pathlib import Path, PurePosixPath
from uuid import uuid4


def build_uuid_storage_path(directory, filename):
    """在指定目录下生成不包含用户原始名称的 UUID 对象键。"""
    directory_path = PurePosixPath(
        str(directory).replace("\\", "/")
    )
    normalized_directory = str(directory_path).strip("/")

    if (
        not normalized_directory
        or directory_path.is_absolute()
        or ".." in directory_path.parts
    ):
        raise ValueError("文件存储目录不合法。")

    suffix = Path(str(filename)).suffix.lower()
    random_filename = f"{uuid4().hex}{suffix}"

    return f"{normalized_directory}/{random_filename}"
