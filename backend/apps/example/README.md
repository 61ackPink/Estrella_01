# Example App

`example` 是 Estrella 后端业务 App 的基础结构示例，不承载真实业务。

## 文件职责
- `models.py`：定义数据模型和模型自身规则。
- `api/serializers.py`：验证 API 输入并组织响应数据。
- `api/views.py`：接收请求并协调业务处理。
- `api/urls.py`：声明本 App 的 API 路由。
- `tests.py`：测试。
- `migrations/`：保存数据库迁移文件。


- 当序列化器数量增加、单个 `serializers.py` 职责过多时，将其拆分为 `serializers/` 目录。
- 当视图数量增加、单个 `views.py` 职责过多时，将其拆分为 `views/` 目录。
- 当测试数量增加、单个 `test.py` 职责过多时，将其拆分为 `tests/` 目录。