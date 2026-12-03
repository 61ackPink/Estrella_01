"""
-*- coding: utf-8 -*-
@File  : 0001_initial.py
@Author: 61ackPink
@Time  : 2026/11/30
@Desc  : 建立海外仓连接表
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="OverseasWarehouseConnection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("provider_code", models.CharField(choices=[("yc", "元仓")], max_length=32, verbose_name="服务商")),
                ("name", models.CharField(max_length=100, verbose_name="连接名称")),
                ("credential_ciphertext", models.TextField(editable=False, verbose_name="凭据密文")),
                ("credentials_configured_at", models.DateTimeField(editable=False, verbose_name="凭据设置时间")),
                ("is_active", models.BooleanField(default=True, verbose_name="是否启用")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="创建时间")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="更新时间")),
            ],
            options={
                "db_table": "overseas_warehouse_connection",
                "verbose_name": "海外仓连接",
                "verbose_name_plural": "海外仓连接",
                "ordering": ["provider_code", "name", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("provider_code", "name"),
                        name="ow_connection_provider_name_uniq",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(provider_code__in=["yc"]),
                        name="ow_connection_provider_valid",
                    ),
                    models.CheckConstraint(
                        condition=~models.Q(credential_ciphertext=""),
                        name="ow_connection_ciphertext_present",
                    ),
                ],
            },
        ),
    ]
