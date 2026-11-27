"""
-*- coding: utf-8 -*-
@File  : 0006_summary_dataset.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 创建短期保存跨仓库存汇总的数据集表
"""

import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0005_product_mapping'),
        ('users', '0005_alter_user_avatar'),
    ]

    operations = [
        migrations.CreateModel(
            name='InventorySummaryDataset',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('filters', models.JSONField(default=dict, verbose_name='查询条件')),
                ('rows', models.JSONField(default=list, verbose_name='固定汇总结果')),
                ('source_versions', models.JSONField(default=list, verbose_name='仓库快照记录')),
                ('mapping_versions', models.JSONField(default=list, verbose_name='商品映射记录')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='创建时间')),
                ('expires_at', models.DateTimeField(db_index=True, verbose_name='失效时间')),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='inventory_summary_datasets', to='users.user', verbose_name='创建者')),
            ],
            options={
                'verbose_name': '跨仓库存数据集',
                'verbose_name_plural': '跨仓库存数据集',
                'db_table': 'inventory_summary_dataset',
                'indexes': [models.Index(fields=['owner', 'expires_at'], name='inv_dataset_owner_expiry_idx')],
            },
        ),
    ]
