#!/usr/bin/env python
"""Django 管理命令入口。"""

import os
import sys


def main():
    """执行 Django 管理命令。"""
    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "config.settings.development",
    )

    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "无法导入 Django。请确认已经激活 estrella 虚拟环境，"
            "并且该环境已经安装 Django。"
        ) from exc

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()