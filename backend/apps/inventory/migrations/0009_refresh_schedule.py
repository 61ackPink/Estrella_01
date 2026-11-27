"""
-*- coding: utf-8 -*-
@File  : 0009_refresh_schedule.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 创建仓库刷新计划与执行状态表
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0008_snapshot_fallback_status'),
    ]

    operations = [
        migrations.CreateModel(
            name='InventoryRefreshSchedule',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('is_enabled', models.BooleanField(default=False, verbose_name='启用定时刷新')),
                ('interval_minutes', models.PositiveSmallIntegerField(default=60, verbose_name='刷新间隔（分钟）')),
                ('next_run_at', models.DateTimeField(default=None, null=True, verbose_name='下次运行时间')),
                ('run_token', models.UUIDField(default=None, editable=False, null=True, verbose_name='执行标记')),
                ('retry_count', models.PositiveSmallIntegerField(default=0, verbose_name='已安排重试次数')),
                ('last_status', models.CharField(choices=[('pending', '等待执行'), ('running', '正在刷新'), ('success', '已刷新'), ('fallback', '已回退'), ('failed', '刷新失败'), ('deferred', '延后执行')], default='pending', max_length=16, verbose_name='最近状态')),
                ('last_started_at', models.DateTimeField(default=None, null=True, verbose_name='最近开始时间')),
                ('last_finished_at', models.DateTimeField(default=None, null=True, verbose_name='最近完成时间')),
                ('last_failure_code', models.CharField(blank=True, default='', max_length=64, verbose_name='最近失败原因')),
                ('source', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='refresh_schedule', to='inventory.inventorystocksource', verbose_name='仓库来源')),
            ],
            options={
                'verbose_name': '库存刷新计划',
                'verbose_name_plural': '库存刷新计划',
                'db_table': 'inventory_refresh_schedule',
                'indexes': [models.Index(fields=['is_enabled', 'next_run_at'], name='inv_refresh_schedule_due_idx')],
            },
        ),
    ]
