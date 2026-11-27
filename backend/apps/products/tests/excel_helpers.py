"""
-*- coding: utf-8 -*-
@File  : excel_helpers.py
@Author: 61ackPink
@Time  : 2026/11/22
@Desc  : 商品 Excel 自动测试工作簿与用户构造辅助
"""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import load_workbook

from apps.products.services import build_product_excel_template
from apps.rbac.models import Role
from apps.users.models import User


EXCEL_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def load_excel_workbook(content, *, data_only=False):
    """从接口响应或服务结果的二进制内容读取工作簿。"""
    return load_workbook(BytesIO(content), data_only=data_only)


def build_product_excel_upload(
    template_type,
    rows,
    *,
    formula_fields=None,
    metadata_updates=None,
    first_header=None,
):
    """基于正式商品模板生成上传接口使用的测试文件。"""
    content = build_product_excel_template(template_type)
    workbook = load_excel_workbook(content)
    data_sheet = workbook["商品数据"]
    field_codes = [cell.value for cell in data_sheet[1]]

    if first_header is not None:
        data_sheet.cell(row=1, column=1, value=first_header)

    formula_field_codes = formula_fields or set()
    for row_index, row_data in enumerate(rows, start=2):
        for column_index, field_code in enumerate(field_codes, start=1):
            value = row_data.get(field_code)
            if field_code in formula_field_codes:
                value = value or "=1+1"
            data_sheet.cell(
                row=row_index,
                column=column_index,
                value=value,
            )

    if metadata_updates:
        metadata_sheet = workbook["模板信息"]
        metadata_rows = {
            row[0].value: row[0].row
            for row in metadata_sheet.iter_rows()
        }
        for key, value in metadata_updates.items():
            metadata_sheet.cell(
                row=metadata_rows[key],
                column=2,
                value=value,
            )

    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return SimpleUploadedFile(
        f"product-{template_type}.xlsx",
        output.getvalue(),
        content_type=EXCEL_CONTENT_TYPE,
    )


def create_product_test_user(username, *, is_root=False, role=None):
    """创建商品接口自动测试用户。"""
    user = User(
        username=username,
        nickname=username,
        status=User.Status.ACTIVE,
        is_root=is_root,
        role=role,
    )
    user.set_password("SecurePassword123!")
    user.save()
    return user


def create_product_test_user_with_permissions(
    username,
    role_code,
    permissions,
):
    """创建拥有指定商品权限的普通测试用户。"""
    role = Role.objects.create(
        name=username,
        code=role_code,
        is_active=True,
    )
    role.permissions.add(*permissions)
    return create_product_test_user(username, role=role)
