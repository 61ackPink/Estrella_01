import json

from django.http import Http404
from django.test import SimpleTestCase, override_settings
from django.urls import path
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from common.api.exceptions import custom_exception_handler
from common.api.renderers.custom_json_renderer import CustomJSONRenderer


class ValidationFailureView(APIView):
    permission_classes = []

    def get(self, request):
        raise exceptions.ValidationError(
            {"username": ["该字段不能为空。"]}
        )


class AuthenticationFailureView(APIView):
    permission_classes = []

    def get(self, request):
        raise exceptions.NotAuthenticated()


class PermissionFailureView(APIView):
    permission_classes = []

    def get(self, request):
        raise exceptions.PermissionDenied()


class MissingResourceView(APIView):
    permission_classes = []

    def get(self, request):
        raise exceptions.NotFound()


urlpatterns = [
    path("validation/", ValidationFailureView.as_view()),
    path("authentication/", AuthenticationFailureView.as_view()),
    path("permission/", PermissionFailureView.as_view()),
    path("missing/", MissingResourceView.as_view()),
]


class CustomExceptionHandlerTests(SimpleTestCase):
    def test_validation_error_keeps_field_error_structure(self):
        field_errors = {"username": ["该字段不能为空。"]}

        response = custom_exception_handler(
            exceptions.ValidationError(field_errors),
            {},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.message, "请求数据校验失败。")
        self.assertEqual(response.data, field_errors)

    def test_common_exceptions_have_stable_overall_messages(self):
        cases = (
            (exceptions.NotAuthenticated(), "身份认证失败，请重新登录。"),
            (exceptions.PermissionDenied(), "当前账号没有执行此操作的权限。"),
            (Http404(), "请求的资源不存在。"),
            (exceptions.MethodNotAllowed("TRACE"), "请求方法不受支持。"),
        )

        for exc, expected_message in cases:
            with self.subTest(exception=type(exc).__name__):
                response = custom_exception_handler(exc, {})
                self.assertEqual(response.message, expected_message)


class CustomJSONRendererTests(SimpleTestCase):
    def render(self, data, status_code, message=None):
        response = Response(data, status=status_code)
        if message is not None:
            response.message = message
        renderer = CustomJSONRenderer()
        content = renderer.render(data, renderer_context={"response": response})
        return json.loads(content)

    def test_error_response_preserves_contract_and_field_errors(self):
        field_errors = {"username": ["该字段不能为空。"]}

        result = self.render(
            field_errors,
            status.HTTP_400_BAD_REQUEST,
            "请求数据校验失败。",
        )

        self.assertEqual(
            result,
            {
                "code": status.HTTP_400_BAD_REQUEST,
                "message": "请求数据校验失败。",
                "data": None,
                "errors": field_errors,
            },
        )

    def test_fallback_messages_are_explicit(self):
        success_result = self.render({"id": 1}, status.HTTP_200_OK)
        error_result = self.render(None, status.HTTP_500_INTERNAL_SERVER_ERROR)

        self.assertEqual(success_result["message"], "请求成功。")
        self.assertEqual(error_result["message"], "请求处理失败。")


@override_settings(ROOT_URLCONF=__name__)
class ExceptionResponseIntegrationTests(SimpleTestCase):
    """验证全局 DRF 配置实际输出统一错误契约。"""

    def setUp(self):
        self.client = APIClient()

    def test_common_api_exceptions_use_explicit_overall_messages(self):
        cases = (
            ("/validation/", 400, "请求数据校验失败。"),
            ("/authentication/", 401, "身份认证失败，请重新登录。"),
            ("/permission/", 403, "当前账号没有执行此操作的权限。"),
            ("/missing/", 404, "请求的资源不存在。"),
        )

        for url, expected_status, expected_message in cases:
            with self.subTest(url=url):
                response = self.client.get(url)
                payload = response.json()
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(payload["code"], expected_status)
                self.assertEqual(payload["message"], expected_message)
                self.assertIsNone(payload["data"])

    def test_validation_response_keeps_field_errors(self):
        payload = self.client.get("/validation/").json()

        self.assertEqual(
            payload["errors"],
            {"username": ["该字段不能为空。"]},
        )
