"""
-*- coding: utf-8 -*-
@File  : 0001_warehouse_configuration.py
@Author: 61ackPink
@Time  : 2026/11/29
@Desc  : 建立海外仓服务商、站点、连接和仓库来源四张配置表
"""

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name='InventoryProvider',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=50, unique=True, validators=[django.core.validators.RegexValidator(message='编码必须以小写字母开头，且只包含小写字母、数字和下划线。', regex='\\A[a-z][a-z0-9_]*\\Z')], verbose_name='服务商编码')),
                ('name', models.CharField(max_length=100, verbose_name='服务商名称')),
                ('is_active', models.BooleanField(default=True, verbose_name='启用状态')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
            ],
            options={
                'verbose_name': '海外仓服务商',
                'verbose_name_plural': '海外仓服务商',
                'db_table': 'inventory_provider',
                'ordering': ['code'],
            },
        ),
        migrations.CreateModel(
            name='InventoryConnection',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=50, validators=[django.core.validators.RegexValidator(message='编码必须以小写字母开头，且只包含小写字母、数字和下划线。', regex='\\A[a-z][a-z0-9_]*\\Z')], verbose_name='连接编码')),
                ('name', models.CharField(max_length=100, verbose_name='连接名称')),
                ('adapter', models.CharField(choices=[('yuancang', '元仓')], max_length=32, verbose_name='ERP 类型')),
                ('credential_profile', models.CharField(max_length=32, validators=[django.core.validators.RegexValidator(message='编码必须以小写字母开头，且只包含小写字母、数字和下划线。', regex='\\A[a-z][a-z0-9_]*\\Z')], verbose_name='凭据配置名称')),
                ('is_active', models.BooleanField(default=True, verbose_name='启用状态')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
                ('provider', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='connections', to='inventory.inventoryprovider', verbose_name='所属服务商')),
            ],
            options={
                'verbose_name': '海外仓 ERP 连接',
                'verbose_name_plural': '海外仓 ERP 连接',
                'db_table': 'inventory_connection',
                'ordering': ['provider_id', 'code'],
            },
        ),
        migrations.CreateModel(
            name='InventorySite',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=50, validators=[django.core.validators.RegexValidator(message='编码必须以小写字母开头，且只包含小写字母、数字和下划线。', regex='\\A[a-z][a-z0-9_]*\\Z')], verbose_name='站点编码')),
                ('name', models.CharField(max_length=100, verbose_name='站点名称')),
                ('country_code', models.CharField(max_length=2, validators=[django.core.validators.RegexValidator(message='国家代码必须是两个大写英文字母。', regex='\\A[A-Z]{2}\\Z')], verbose_name='国家代码')),
                ('is_active', models.BooleanField(default=True, verbose_name='启用状态')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
                ('provider', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='sites', to='inventory.inventoryprovider', verbose_name='所属服务商')),
            ],
            options={
                'verbose_name': '海外仓国家站点',
                'verbose_name_plural': '海外仓国家站点',
                'db_table': 'inventory_site',
                'ordering': ['provider_id', 'code'],
            },
        ),
        migrations.CreateModel(
            name='InventoryStockSource',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('warehouse_code', models.CharField(max_length=100, verbose_name='ERP 仓库编码')),
                ('external_site_code', models.CharField(blank=True, max_length=100, verbose_name='ERP 站点编码')),
                ('is_active', models.BooleanField(default=True, verbose_name='启用状态')),
                # 已有开发库按这份结构接入，下一条迁移再移除旧刷新字段。
                ('refresh_token', models.UUIDField(editable=False, null=True, verbose_name='刷新标记')),
                ('refresh_blocked_until', models.DateTimeField(editable=False, null=True, verbose_name='刷新保护截止时间')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
                ('connection', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='stock_sources', to='inventory.inventoryconnection', verbose_name='所属连接')),
                ('site', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='stock_sources', to='inventory.inventorysite', verbose_name='关联站点')),
            ],
            options={
                'verbose_name': '库存来源',
                'verbose_name_plural': '库存来源',
                'db_table': 'inventory_stock_source',
            },
        ),
        migrations.AddConstraint(
            model_name='inventoryconnection',
            constraint=models.UniqueConstraint(fields=('provider', 'code'), name='inventory_connection_provider_code_uniq'),
        ),
        migrations.AddConstraint(
            model_name='inventorysite',
            constraint=models.UniqueConstraint(fields=('provider', 'code'), name='inventory_site_provider_code_uniq'),
        ),
        migrations.AddConstraint(
            model_name='inventorystocksource',
            constraint=models.UniqueConstraint(fields=('connection', 'warehouse_code'), name='inventory_source_connection_warehouse_uniq'),
        ),
    ]
