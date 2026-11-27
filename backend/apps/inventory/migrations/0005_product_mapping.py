"""
-*- coding: utf-8 -*-
@File  : 0005_product_mapping.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 创建站点的外部 SKU 与内部商品映射表
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0004_snapshot_account_fingerprint'),
        ('products', '0004_alter_productattachment_table_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='InventoryProductMapping',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('account_fingerprint', models.CharField(max_length=64, verbose_name='来源账号标记')),
                ('external_sku', models.CharField(max_length=200, verbose_name='ERP 商品 SKU')),
                ('external_sku_key', models.CharField(max_length=64, verbose_name='SKU 比较标记')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
                ('connection', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='product_mappings', to='inventory.inventoryconnection', verbose_name='来源连接')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='inventory_mappings', to='products.product', verbose_name='内部商品')),
                ('site', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='product_mappings', to='inventory.inventorysite', verbose_name='平台站点')),
            ],
            options={
                'verbose_name': '库存商品映射',
                'verbose_name_plural': '库存商品映射',
                'db_table': 'inventory_product_mapping',
                'ordering': ['site_id', 'external_sku', 'id'],
                'constraints': [models.UniqueConstraint(fields=('site', 'external_sku_key'), name='inventory_mapping_site_sku_uniq'), models.UniqueConstraint(fields=('site', 'product'), name='inventory_mapping_site_product_uniq')],
            },
        ),
    ]
