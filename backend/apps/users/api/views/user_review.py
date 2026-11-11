"""
-*- coding: utf-8 -*-
@File  : user_review.py
@Author: 61ackPink
@Time  : 2026/10/23
@Desc  : 用户审核接口
"""

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import OperationLog
from apps.audit.services import (
    build_audit_context,
    create_operation_log,
)
from apps.rbac.permissions import HasRBACPermission
from apps.users.api.serializers import (
    UserReviewInfoSerializer,
    UserReviewSerializer,
)
from apps.users.exceptions import UserReviewError
from apps.users.models import User
from apps.users.services import review_user
from common.api.responses import CustomResponse


class UserReviewView(APIView):
    """审核用户。"""

    permission_classes = [
        IsAuthenticated,
        HasRBACPermission,
    ]
    permission_map = {
        "POST": "users.review",
    }

    def post(self, request, user_id):
        """保存通过或拒绝结果。"""
        serializer = UserReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        audit_context = build_audit_context(request)

        try:
            user = review_user(
                user_id=user_id,
                reviewer=request.user,
                audit_context=audit_context,
                **serializer.validated_data,
            )
        except UserReviewError as exc:
            target_user = User.objects.filter(pk=user_id).first()

            if target_user and exc.code == "user_not_pending":
                create_operation_log(
                    operator=request.user,
                    module="users",
                    action="users.review",
                    action_name="审核用户",
                    summary=(
                        f"审核用户 {target_user.username} 失败。"
                    ),
                    target_type="user",
                    target_id=target_user.pk,
                    target_name=target_user.username,
                    changes={
                        "attempted_result": (
                            serializer.validated_data["result"]
                        ),
                    },
                    result=OperationLog.Result.FAILED,
                    failure_code=exc.code,
                    failure_message=exc.message,
                    audit_context=audit_context,
                )

            raise ValidationError(
                {
                    "code": exc.code,
                    "message": exc.message,
                }
            ) from exc

        if serializer.validated_data["result"] == "approved":
            message = "用户审核通过。"
        else:
            message = "用户申请已拒绝。"

        return CustomResponse(
            data=UserReviewInfoSerializer(
                user,
                context={
                    "request": request,
                },
            ).data,
            message=message,
            status=status.HTTP_200_OK,
        )
