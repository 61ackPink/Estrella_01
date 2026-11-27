"""
-*- coding: utf-8 -*-
@File  : constants.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品模块固定业务限制
"""


PRODUCT_ATTACHMENT_MAX_COUNT = 100
PRODUCT_ATTACHMENT_MAX_FILE_SIZE = 100 * 1024 * 1024
PRODUCT_ATTACHMENT_ALLOWED_EXTENSIONS = {
    ".ai",
    ".docx",
    ".pdf",
    ".psd",
    ".xlsx",
    ".zip",
}
PRODUCT_ATTACHMENT_MIME_TYPES = {
    ".ai": "application/postscript",
    ".docx": (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document"
    ),
    ".pdf": "application/pdf",
    ".psd": "image/vnd.adobe.photoshop",
    ".xlsx": (
        "application/vnd.openxmlformats-officedocument."
        "spreadsheetml.sheet"
    ),
    ".zip": "application/zip",
}
