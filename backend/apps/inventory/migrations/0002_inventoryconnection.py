"""
-*- coding: utf-8 -*-
@File  : 0002_inventoryconnection.py
@Author: 61ackPink
@Time  : 2026/11/27
@Desc  : 创建海外仓连接配置表
"""

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0001_initial'),
    ]

    operations = [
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
                'constraints': [models.UniqueConstraint(fields=('provider', 'code'), name='inventory_connection_provider_code_uniq')],
            },
        ),
    ]
