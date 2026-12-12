"""
-*- coding: utf-8 -*-
@File  : test_02.py
@Desc  : 测试元仓 HTTP 连接复用前后的请求耗时
"""

import os
import logging
from statistics import mean
from time import perf_counter
from unittest.mock import patch

import django
import requests

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
django.setup()

from apps.integrations.services.connections import load_connection_access
from apps.integrations.warehouse.yc.api.auth import get_token
from apps.integrations.warehouse.yc.api.client import YcClient
from apps.integrations.warehouse.yc.config import (
    http_config,
    url_config,
)

logger = logging.getLogger(__name__)


def request_stock(client: YcClient, *, token: str, code: str) -> float:
    """
    请求一次元仓库存接口，并统计执行耗时。

    Args:
        client: 元仓请求客户端。
        token: 元仓授权 Token。
        code: 海外仓仓库编码。

    Returns:
        本次请求耗时，单位为毫秒。
    """

    # 1. 准备库存查询参数。
    url = url_config.api_config["stock_list"]["url"]

    payload = {
        "warehouseCode": code,
        "page": 1,
        "prePage": http_config.MAX_PAGE_SIZE,
    }

    # 2. 记录请求开始时间。
    start_time = perf_counter()

    # 3. 使用现有客户端发送库存请求。
    response = client.post(
        url=url,
        payload=payload,
        token=token,
    )

    # 4. 计算本次请求耗时。
    elapsed_ms = (perf_counter() - start_time) * 1000

    # 5. 校验确实获取到了库存列表。
    data = response.get("data")

    if not isinstance(data, dict) or not isinstance(data.get("list"), list):
        raise ValueError("元仓返回的库存数据不正确。")

    return elapsed_ms


def compare_http_requests():
    """
    对比普通 HTTP 请求和 Session 连接复用的耗时。
    """

    # 1. 测试参数。
    connection_id = 7
    code = "055"
    request_count = 5

    # 2. 读取第三方连接信息及凭据。
    connection, credentials, credential_version = load_connection_access(
        connection_id
    )

    # 3. 提前获取 Token，避免授权耗时影响测试结果。
    client = YcClient()

    token = get_token(
        client,
        connection_id=connection.pk,
        credential_version=credential_version,
        credentials=credentials,
    )

    # 4. 分别保存两种请求方式的耗时。
    normal_times = []
    session_times = []

    # ================== 普通 HTTP 请求 ==================

    logger.info("开始测试普通 requests.post 请求")

    # 普通组每次调用 requests.post，避免复用公共连接池。
    with patch("apps.integrations.warehouse.yc.common.http.get_session", return_value=requests):
        for index in range(1, request_count + 1):

            elapsed_ms = request_stock(
                client,
                token=token,
                code=code,
            )

            normal_times.append(elapsed_ms)

            logger.info(
                "普通请求，第 %s 次，耗时 %.2fms",
                index,
                elapsed_ms,
            )

    # ================== Session 连接复用 ==================

    logger.info("开始测试 Session 连接复用")

    # 5. 创建一个 Session，供后续五次请求共同使用。
    with requests.Session() as session:

        # 6. 对照组固定使用同一个独立会话。
        with patch("apps.integrations.warehouse.yc.common.http.get_session", return_value=session):
            for index in range(1, request_count + 1):

                # 清除 Cookie，避免 Cookie 影响对比结果。
                session.cookies.clear()

                elapsed_ms = request_stock(
                    client,
                    token=token,
                    code=code,
                )

                session_times.append(elapsed_ms)

                logger.info(
                    "Session 请求，第 %s 次，耗时 %.2fms",
                    index,
                    elapsed_ms,
                )

    # ================== 统计测试结果 ==================

    # 7. 计算两种方式的平均耗时。
    normal_avg = mean(normal_times)
    session_avg = mean(session_times)

    # 8. 排除首次请求，对比后续请求的平均耗时。
    normal_repeated_avg = mean(normal_times[1:])
    session_repeated_avg = mean(session_times[1:])

    # 9. 计算后续请求耗时降低的百分比。
    improvement = (
        (normal_repeated_avg - session_repeated_avg)
        / normal_repeated_avg
        * 100
    )

    # 10. 输出最终测试结果。
    logger.info("================== HTTP 测试结果 ==================")

    logger.info("普通请求，首次耗时 %.2fms", normal_times[0])
    logger.info("Session 请求，首次耗时 %.2fms", session_times[0])

    logger.info("普通请求，平均耗时 %.2fms", normal_avg)
    logger.info("Session 请求，平均耗时 %.2fms", session_avg)

    logger.info("普通请求，后续平均耗时 %.2fms", normal_repeated_avg)
    logger.info("Session 请求，后续平均耗时 %.2fms", session_repeated_avg)

    logger.info("后续请求耗时降低 %.2f%%", improvement)


if __name__ == "__main__":
    compare_http_requests()