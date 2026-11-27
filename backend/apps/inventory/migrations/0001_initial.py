"""
-*- coding: utf-8 -*-
@File  : 0001_initial.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 创建海外仓服务商和国家站点表
"""

from django.core.validators import RegexValidator
from django.db import migrations, models
from django.db.models.deletion import PROTECT


code_validator = RegexValidator(
    regex=r"\A[a-z][a-z0-9_]*\Z",
    message="编码必须以小写字母开头，且只包含小写字母、数字和下划线。",
)


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="InventoryProvider",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField("服务商编码", max_length=50, unique=True, validators=[code_validator])),
                ("name", models.CharField("服务商名称", max_length=100)),
                ("is_active", models.BooleanField("启用状态", default=True)),
                ("created_at", models.DateTimeField("创建时间", auto_now_add=True)),
                ("updated_at", models.DateTimeField("更新时间", auto_now=True)),
            ],
            options={
                "verbose_name": "海外仓服务商",
                "verbose_name_plural": "海外仓服务商",
                "db_table": "inventory_provider",
                "ordering": ["code"],
            },
        ),
        migrations.CreateModel(
            name="InventorySite",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField("站点编码", max_length=50, validators=[code_validator])),
                ("name", models.CharField("站点名称", max_length=100)),
                ("country_code", models.CharField(
                    "国家代码",
                    max_length=2,
                    validators=[RegexValidator(
                        regex=r"\A[A-Z]{2}\Z",
                        message="国家代码必须是两个大写英文字母。",
                    )],
                )),
                ("is_active", models.BooleanField("启用状态", default=True)),
                ("created_at", models.DateTimeField("创建时间", auto_now_add=True)),
                ("updated_at", models.DateTimeField("更新时间", auto_now=True)),
                ("provider", models.ForeignKey(
                    to="inventory.inventoryprovider",
                    verbose_name="所属服务商",
                    related_name="sites",
                    on_delete=PROTECT,
                )),
            ],
            options={
                "verbose_name": "海外仓国家站点",
                "verbose_name_plural": "海外仓国家站点",
                "db_table": "inventory_site",
                "ordering": ["provider_id", "code"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("provider", "code"),
                        name="inventory_site_provider_code_uniq",
                    ),
                ],
            },
        ),
    ]
