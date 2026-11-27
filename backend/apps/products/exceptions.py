"""
-*- coding: utf-8 -*-
@File  : exceptions.py
@Author: 61ackPink
@Time  : 2026/11/20
@Desc  : 商品模块业务异常
"""


class ProductCategoryManageError(Exception):
    """商品分类管理错误。"""

    def __init__(
        self,
        message,
        code="product_category_manage_error",
    ):
        self.message = message
        self.code = code
        super().__init__(message)


class ProductTagManageError(Exception):
    """商品标签管理错误。"""

    def __init__(
        self,
        message,
        code="product_tag_manage_error",
    ):
        self.message = message
        self.code = code
        super().__init__(message)


class ProductManageError(Exception):
    """商品主档管理错误。"""

    def __init__(
        self,
        message,
        code="product_manage_error",
        details=None,
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(message)


class ProductAttachmentManageError(Exception):
    """商品附件创建、访问和维护错误。"""

    def __init__(
        self,
        message,
        code="product_attachment_manage_error",
        details=None,
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(message)


class ProductAttachmentStorageError(Exception):
    """商品附件私有存储不可用错误。"""

    def __init__(self):
        super().__init__("商品附件私有存储暂时不可用。")


class ProductAttachmentAccessError(Exception):
    """商品附件授权访问解析错误。"""

    def __init__(self, message, *, code):
        self.message = message
        self.code = code
        super().__init__(message)


class ProductExcelPreviewError(Exception):
    """商品 Excel 文件级校验错误。"""

    def __init__(self, message, code="product_excel_preview_error"):
        self.message = message
        self.code = code
        super().__init__(message)


class ProductExcelImportError(Exception):
    """商品 Excel 导入确认或执行错误。"""

    def __init__(
        self,
        message,
        code="product_excel_import_error",
        details=None,
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(message)


class ProductExcelExportError(Exception):
    """商品 Excel 导出契约或查询范围错误。"""

    def __init__(
        self,
        message,
        code="product_excel_export_error",
        details=None,
    ):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(message)
