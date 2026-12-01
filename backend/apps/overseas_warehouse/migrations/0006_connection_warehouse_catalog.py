"""
-*- coding: utf-8 -*-
@File  : 0006_connection_warehouse_catalog.py
@Author: 61ackPink
@Time  : 2026/12/01
@Desc  : 建立连接的仓库清单和最近同步时间
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('overseas_warehouse', '0005_remove_warehouse_binding'),
    ]

    operations = [
        migrations.AddField(
            model_name='overseaswarehouseconnection',
            name='warehouses_synced_at',
            field=models.DateTimeField(blank=True, editable=False, null=True, verbose_name='仓库最近同步时间'),
        ),
        migrations.CreateModel(
            name='ConnectionWarehouse',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('warehouse_code', models.CharField(max_length=100, verbose_name='服务商仓库编码')),
                ('warehouse_code_key', models.CharField(max_length=100, verbose_name='仓库编码比较键')),
                ('name', models.CharField(blank=True, max_length=200, null=True, verbose_name='仓库名称')),
                ('site_code', models.CharField(blank=True, max_length=100, null=True, verbose_name='站点编码')),
                ('is_available', models.BooleanField(default=True, verbose_name='服务商已开通')),
                ('connection', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='synced_warehouses', to='overseas_warehouse.overseaswarehouseconnection', verbose_name='海外仓连接')),
            ],
            options={
                'verbose_name': '海外仓同步仓库',
                'verbose_name_plural': '海外仓同步仓库',
                'db_table': 'overseas_warehouse_connection_warehouse',
                'ordering': ['warehouse_code', 'id'],
                'constraints': [models.UniqueConstraint(fields=('connection', 'warehouse_code_key'), name='ow_synced_warehouse_code_uniq')],
            },
        ),
    ]
