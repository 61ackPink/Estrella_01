"""
-*- coding: utf-8 -*-
@File  : 0003_stock_snapshots.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 创建仓库来源、库存快照和明细三张表
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0002_inventoryconnection'),
    ]

    operations = [
        migrations.CreateModel(
            name='InventoryStockSource',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('warehouse_code', models.CharField(max_length=100, verbose_name='ERP 仓库编码')),
                ('external_site_code', models.CharField(blank=True, max_length=100, verbose_name='ERP 站点编码')),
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
        migrations.CreateModel(
            name='InventoryStockSnapshot',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fetched_at', models.DateTimeField(verbose_name='完整读取时间')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='入库时间')),
                ('source', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='snapshots', to='inventory.inventorystocksource', verbose_name='库存来源')),
            ],
            options={
                'verbose_name': '库存快照',
                'verbose_name_plural': '库存快照',
                'db_table': 'inventory_stock_snapshot',
                'ordering': ['-fetched_at', '-id'],
            },
        ),
        migrations.CreateModel(
            name='InventoryStockRecord',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('position', models.PositiveIntegerField(verbose_name='快照行号')),
                ('external_sku', models.CharField(max_length=200, verbose_name='ERP 商品 SKU')),
                ('external_site_code', models.CharField(blank=True, max_length=100, verbose_name='该行 ERP 站点编码')),
                ('total', models.DecimalField(blank=True, decimal_places=8, max_digits=30, null=True, verbose_name='总库存')),
                ('available', models.DecimalField(blank=True, decimal_places=8, max_digits=30, null=True, verbose_name='可用库存')),
                ('waiting_for_shelf', models.DecimalField(blank=True, decimal_places=8, max_digits=30, null=True, verbose_name='待上架库存')),
                ('preparing', models.DecimalField(blank=True, decimal_places=8, max_digits=30, null=True, verbose_name='备货数量')),
                ('transferring', models.DecimalField(blank=True, decimal_places=8, max_digits=30, null=True, verbose_name='调拨数量')),
                ('snapshot', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='records', to='inventory.inventorystocksnapshot', verbose_name='库存快照')),
            ],
            options={
                'verbose_name': '库存快照明细',
                'verbose_name_plural': '库存快照明细',
                'db_table': 'inventory_stock_record',
                'ordering': ['position'],
                'constraints': [models.UniqueConstraint(fields=('snapshot', 'position'), name='inventory_record_snapshot_position_uniq')],
            },
        ),
        migrations.AddConstraint(
            model_name='inventorystocksource',
            constraint=models.UniqueConstraint(fields=('connection', 'warehouse_code'), name='inventory_source_connection_warehouse_uniq'),
        ),
        migrations.AddIndex(
            model_name='inventorystocksnapshot',
            index=models.Index(fields=['source', '-fetched_at', '-id'], name='inv_snapshot_source_time_idx'),
        ),
    ]
