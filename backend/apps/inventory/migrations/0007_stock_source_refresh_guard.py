"""
-*- coding: utf-8 -*-
@File  : 0007_stock_source_refresh_guard.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 保存仓库刷新标记和保护截止时间
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0006_summary_dataset'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventorystocksource',
            name='refresh_blocked_until',
            field=models.DateTimeField(editable=False, null=True, verbose_name='刷新保护截止时间'),
        ),
        migrations.AddField(
            model_name='inventorystocksource',
            name='refresh_token',
            field=models.UUIDField(editable=False, null=True, verbose_name='刷新标记'),
        ),
    ]
