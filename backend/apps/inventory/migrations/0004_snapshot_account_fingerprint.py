"""
-*- coding: utf-8 -*-
@File  : 0004_snapshot_account_fingerprint.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 给库存快照记录账号标记，避免换账号后混用库存
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0003_stock_snapshots'),
    ]

    operations = [
        migrations.AddField(
            model_name='inventorystocksnapshot',
            name='account_fingerprint',
            field=models.CharField(blank=True, default='', max_length=64, verbose_name='账号识别标记'),
        ),
    ]
