"""
-*- coding: utf-8 -*-
@File  : 0010_stock_source_is_active.py
@Author: 61ackPink
@Time  : 2026/11/28
@Desc  : 为已登记仓库来源增加独立启停状态
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0009_refresh_schedule'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventorystocksource',
            name='is_active',
            field=models.BooleanField(default=True, verbose_name='启用状态'),
        ),
    ]
