"""
-*- coding: utf-8 -*-
@File  : 0009_bundle_image_urls.py
@Author: 61ackPink
@Time  : 2026/12/03
@Desc  : 给组合和子件增加图片地址，旧记录可以留空
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("overseas_warehouse", "0008_bundle_source_timestamps"),
    ]

    operations = [
        migrations.AddField(
            model_name="bundlemapping",
            name="image_url",
            field=models.URLField("组合图片地址", max_length=2048, null=True, blank=True),
        ),
        migrations.AddField(
            model_name="bundlemappingitem",
            name="image_url",
            field=models.URLField("子件图片地址", max_length=2048, null=True, blank=True),
        ),
    ]
