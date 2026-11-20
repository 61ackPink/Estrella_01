# Estrella

Estrella 是一个基于 Django REST Framework 与 Vue 3 的企业后台管理基础项目。

当前版本已包含用户系统、JWT 身份认证、用户管理、RBAC 权限控制、操作日志、后台管理界面和基础仪表盘，可以作为其他内部管理项目的开发起点。

## 主要功能

### 用户系统

- 用户注册申请
- 用户登录和退出
- JWT Access Token 与 Refresh Token
- Token 刷新
- 当前用户信息
- 个人资料管理
- 密码修改
- 用户注册审核
- 用户启用、停用和恢复
- 用户删除
- 根管理员
- 登录和注册限制

### RBAC 权限系统

- 角色管理
- 页面管理
- 操作权限管理
- 角色页面授权
- 角色操作权限授权
- 用户角色分配
- 用户页面权限判断
- 用户操作权限判断
- 前端动态页面与菜单
- 系统页面和权限初始化命令

### 操作日志

- 记录用户系统和 RBAC 的重要业务操作
- 记录成功和失败的操作结果
- 保存操作人、角色和被操作对象快照
- 保存请求方法、请求路径和 IP 地址
- 保存字段变更前后的结构化内容
- 自动隐藏密码、Token、API 密钥等敏感字段
- 支持按操作人、对象、操作摘要和结果查询日志
- 支持操作日志列表和详情展示
- 支持在用户、角色、页面和权限详情中查看对象操作记录
- 通过 `audit_logs.view` 权限控制日志访问

### 前端

- 登录和申请加入页面
- 后台管理布局
- 响应式侧边栏
- 仪表盘
- 个人资料
- 用户管理
- 角色管理
- 页面管理
- 操作权限管理
- 操作日志管理
- 统一消息提示
- 统一确认弹窗
- 统一表单和列表组件
- 键盘操作支持

## 技术栈

### 后端

- Python 3.10+
- Django 5.2
- Django REST Framework
- MySQL 8
- PyJWT
- django-environ
- django-cors-headers
- Pillow

### 前端

- Vue 3
- TypeScript
- Vite
- Pinia
- Vue Router
- Axios
- Vitest
- ESLint
- Prettier

推荐使用 Node.js 24。项目当前要求：

```text
Node.js ^22.18.0 或 >=24.12.0
```

## 项目结构

```text
Estrella/
├── backend/
│   ├── apps/
│   │   ├── audit/           操作日志模块
│   │   ├── dashboard/       仪表盘模块
│   │   ├── example/         业务 App 结构示例
│   │   ├── rbac/            RBAC 权限模块
│   │   └── users/           用户模块
│   ├── common/              公共响应、分页和日志组件
│   ├── config/              Django 项目配置
│   ├── .env.example         后端环境变量示例
│   ├── manage.py
│   └── requirements.txt
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── api/             API 请求封装
│   │   ├── components/      公共组件
│   │   ├── layouts/         页面布局
│   │   ├── modules/         认证等功能模块
│   │   ├── router/          前端路由
│   │   ├── stores/          Pinia 状态管理
│   │   └── views/           页面
│   ├── .env.example         前端环境变量示例
│   ├── package.json
│   └── package-lock.json
├── .gitignore
└── README.md
```

## 开发环境准备

需要提前安装：

- Git
- Python 3.10 或更高版本
- Node.js 22.18 或更高版本
- npm
- MySQL 8

## 后端配置

### 1. 进入后端目录

```bash
cd backend
```

### 2. 创建虚拟环境

```bash
python -m venv .venv
```

在 Git Bash 中激活：

```bash
source .venv/Scripts/activate
```

在 PowerShell 中激活：

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. 安装依赖

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. 创建环境变量文件

复制：

```text
backend/.env.example
```

并保存为：

```text
backend/.env
```

需要配置的变量：

```dotenv
DJANGO_SECRET_KEY=替换为本地Django密钥
DJANGO_DEBUG=True

DB_NAME=estrella
DB_USER=estrella_user
DB_PASSWORD=替换为数据库密码
DB_HOST=localhost
DB_PORT=3306

JWT_SECRET_KEY=替换为JWT签名密钥
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_MINUTES=30
JWT_REFRESH_TOKEN_DAYS=7
```

`.env` 包含密码和密钥，不得提交到 Git。

### 5. 准备 MySQL

在 MySQL 中创建数据库和用户，名称及密码应与 `.env` 保持一致。

建议数据库使用：

```text
字符集：utf8mb4
排序规则：utf8mb4_unicode_ci
```

### 6. 执行数据库迁移

```bash
python manage.py migrate
```

### 7. 初始化 RBAC

```bash
python manage.py init_rbac_permissions
```

此命令会创建或更新：

- 系统管理目录
- 用户管理页面
- 角色管理页面
- 页面管理页面
- 操作权限管理页面
- 操作日志页面
- 用户、角色、页面、权限和操作日志相关操作权限

该命令可以重复执行。

### 8. 创建根管理员

```bash
python manage.py create_root_user
```

按照提示输入：

- 用户名
- 昵称
- 邮箱
- 密码
- 确认密码

根管理员默认处于启用状态，并拥有根管理员标识。

### 9. 启动后端

```bash
python manage.py runserver
```

默认地址：

```text
http://127.0.0.1:8000
```

主要 API 前缀：

```text
/api/users/
/api/rbac/
/api/audit/
/api/dashboard/
```

## 前端配置

### 1. 进入前端目录

在另一个终端中执行：

```bash
cd frontend
```

### 2. 安装依赖

首次安装推荐使用锁文件：

```bash
npm ci
```

### 3. 创建前端环境变量

复制：

```text
frontend/.env.example
```

并保存为：

```text
frontend/.env.development.local
```

默认内容：

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
```

### 4. 启动前端

```bash
npm run dev
```

终端会显示实际访问地址，通常为：

```text
http://localhost:5173
```

## 测试与检查

### 后端测试

在 `backend/` 目录执行：

```bash
python manage.py test
```

也可以只运行指定模块：

```bash
python manage.py test apps.users
python manage.py test apps.rbac
python manage.py test apps.audit
python manage.py test apps.dashboard
```

测试数据库配置位于开发环境设置中。

### 前端单元测试

在 `frontend/` 目录执行：

```bash
npm run test:unit
```

单次运行可使用：

```bash
npm run test:unit -- --run
```

### 前端类型检查

```bash
npm run type-check
```

### 前端生产构建

```bash
npm run build
```

构建结果位于：

```text
frontend/dist/
```

该目录属于生成文件，不提交到 Git。

### 前端代码检查

```bash
npm run lint
```

注意：当前 lint 命令包含自动修复参数，执行后可能修改源文件。执行完应检查：

```bash
git diff
```

### 前端格式化

```bash
npm run format
```

格式化也可能修改文件，执行后应检查 Git 差异。

## Git 分支

项目使用以下分支：

- `main`：稳定版本
- `develop`：日常集成开发
- `feat/*`：新功能
- `fix/*`：问题修复
- `chore/*`：工程维护
- `docs/*`：仓库文档

日常开发应从 `develop` 创建工作分支：

```bash
git switch develop
git pull --ff-only origin develop
git switch -c feat/功能名称
```

开发完成后合并回 `develop`。

阶段版本稳定后，再将 `develop` 合并到 `main` 并创建标签。

## 版本标签

当前版本标签：

- `backend-base-v1.0.0`：早期 Django 后端基础模板
- `project-base-v1.0.1`：包含用户系统、RBAC 和前端管理界面的基础版本
- `project-base-v1.1.0`：增加操作日志、日志查询和对象操作记录的基础版本

标签一旦发布，不应随意移动或覆盖。后续修复应创建新版本。

从 `project-base-v1.0.1` 升级到 `project-base-v1.1.0` 后，需要执行：

```bash
cd backend
python manage.py migrate
python manage.py init_rbac_permissions
```

数据库迁移会创建操作日志数据表，权限初始化命令会创建或更新操作日志页面及查看权限。

## 从基础版本创建新项目

克隆指定基础版本：

```bash
git clone --branch project-base-v1.1.0 --depth 1 git@github.com:61ackPink/Estrella.git NewProject
cd NewProject
```

由于检出标签后处于 detached HEAD，需要创建新分支：

```bash
git switch -c main
```

移除 Estrella 的远程地址，防止误推：

```bash
git remote remove origin
```

创建新项目仓库后，连接新的远程地址：

```bash
git remote add origin 新项目仓库地址
git push -u origin main
```

新项目通常需要修改：

- 页面中的 `Estrella` 名称
- 浏览器页面标题
- 数据库名称和数据库用户
- LocalStorage 键名前缀
- `.env` 配置
- GitHub 远程地址

## 本地文件与安全

以下内容不得提交：

- `.env`
- 数据库密码
- Django 和 JWT 密钥
- GitHub Token
- ERP API 密钥
- 私钥和证书
- `db.sqlite3`
- `backend/media/`
- `frontend/node_modules/`
- `frontend/dist/`
- IDE 本地配置

生产环境必须：

- 设置 `DJANGO_DEBUG=False`
- 使用独立强随机 Django 密钥
- 使用独立强随机 JWT 密钥
- 使用安全数据库密码
- 配置正确的允许域名和跨域来源
- 使用 HTTPS
- 使用正式的静态文件和媒体文件服务
- 不直接使用 Django 开发服务器

## 本地开发文档

`docs/rule/` 保存需要随仓库同步的正式开发和 Git 规范。`docs/` 下的规划、进度、模块笔记等内部资料默认被 `.gitignore` 忽略，不会通过 GitHub 在多台电脑之间同步。

本地内部文档应由使用者另外备份；项目内部文档入口不在本 README 中维护。
