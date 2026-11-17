"""按业务用途获取文件存储。"""

from django.core.files.storage import storages


def get_public_media_storage():
    """返回头像和普通商品图使用的公共图片存储。"""
    return storages["public_media"]
