"""元仓 HTTP 公共请求与开放 API 业务校验。"""

from unittest.mock import patch
from urllib.parse import urlsplit

import requests
from django.test import SimpleTestCase

from apps.integrations.warehouse.yc.common import http
from apps.integrations.warehouse.yc.api.client import YcClient, YcRequestsError
from apps.integrations.warehouse.yc.config import http_config, url_config


class YcHttpTests(SimpleTestCase):
    def setUp(self):
        session = patch.object(http, "get_session")
        self.post = session.start().return_value.post
        self.addCleanup(session.stop)
        self.response = self.post.return_value.__enter__.return_value
        self.response.status_code = 200
        self.client = YcClient()
        self.url = url_config.api_config["stock_list"]["url"]
        self.web_url = url_config.web_config["login"]["url"]

    def test_api_headers_and_streamed_response(self):
        self.response.iter_content.return_value = [b'{"state":"000001",', b'"data":[]}']
        result = self.client.post(self.url, {"page": 1}, token="sample")
        self.assertEqual(result, {"state": "000001", "data": []})
        self.post.assert_called_once_with(
            url=self.url, json={"page": 1},
            headers={"Accept": "application/json", "Authorization": "Bearer sample"},
            timeout=http_config.REQUEST_TIMEOUT_SECONDS, allow_redirects=False, stream=True,
        )
        self.client.post(self.url, {})
        self.assertNotIn("Authorization", self.post.call_args.kwargs["headers"])

    def test_api_rejects_web_and_insecure_urls_before_sending(self):
        for url in (self.web_url, self.url.replace("https:", "http:"), "https://[invalid"):
            with self.assertRaises(YcRequestsError) as error:
                self.client.post(url, {}, token="sample")
            self.assertEqual(error.exception.code, "yc_invalid_url")
        self.post.assert_not_called()

    def test_business_state_is_handled_by_each_client(self):
        self.response.iter_content.return_value = [b'{"state":"000429"}']
        result = http.post_json(
            self.web_url, {}, base_url=urlsplit(url_config.pub_config["web_base_url"]["url"]),
            headers={"sign": "sample"}, timeout=15,
        )
        self.assertEqual(result["state"], "000429")
        self.assertEqual(self.post.call_args.kwargs["timeout"], 15)
        with self.assertRaises(YcRequestsError) as error:
            self.client.post(self.url, {})
        self.assertEqual(error.exception.provider_state, "000429")

    def test_invalid_response_and_size_limit(self):
        for body in (b'[]', b'bad json', b'{}', b'{"state":1}'):
            self.response.iter_content.return_value = [body]
            with self.assertRaises(YcRequestsError) as error:
                self.client.post(self.url, {})
            self.assertEqual(error.exception.code, "yc_invalid_response")
        with patch.object(http_config, "MAX_RESPONSE_BYTES", 12):
            self.response.iter_content.return_value = [b'{"state":', b'"000001"}']
            with self.assertRaises(YcRequestsError) as error:
                self.client.post(self.url, {})
            self.assertEqual(error.exception.code, "yc_invalid_response")

    def test_http_status_and_network_errors(self):
        self.response.status_code = 403
        with self.assertRaises(YcRequestsError) as error:
            self.client.post(self.url, {})
        self.assertEqual(error.exception.http_status, 403)
        for failure, code in ((requests.Timeout, "yc_timeout"), (requests.ConnectionError, "yc_request_failed")):
            self.post.side_effect = failure
            with self.assertRaises(YcRequestsError) as error:
                self.client.post(self.url, {})
            self.assertEqual(error.exception.code, code)
