"""
-*- coding: utf-8 -*-
@File  : 0008_snapshot_fallback_status.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 为库存快照保存最近一次回退时间和原因
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0007_stock_source_refresh_guard'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventorystocksnapshot',
            name='last_fallback_at',
            field=models.DateTimeField(editable=False, null=True, verbose_name='最后一次回退时间'),
        ),
        migrations.AddField(
            model_name='inventorystocksnapshot',
            name='last_fallback_code',
            field=models.CharField(blank=True, editable=False, max_length=64, verbose_name='最后一次回退原因'),
        ),
    ]
