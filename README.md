# 寓见 · 房屋租赁

寓见把找房、看房、签约和退租放在同一套系统里。租客可以浏览房源，也可以把预算和生活需求告诉找房助手，查看每套推荐的理由。房东、平台运营和系统管理员各有业务入口。

[在线预览](https://39.105.96.138/) · [本地启动](#本地启动) · [智能找房](#智能找房) · [测试](#测试) · [部署](#部署)

![寓见首页的标语轮播与找房筛选](docs/images/home.jpg)

## 四种身份

| 身份 | 可操作的业务 |
| --- | --- |
| 租客 | 浏览、筛选和收藏房源，与找房助手对话，发起预约和租赁意向，确认合同，办理退租并评价 |
| 房东 | 提交身份认证和房源，处理看房请求和租赁意向，确认合同，办理入住交割与退租验收 |
| 平台运营 | 审核认证和房源，查看审核历史，处理举报及客服工单，发布公告，查看业务汇总和资金流水 |
| 系统管理员 | 查看业务指标、数据库和缓存服务状态 |

访客可直接浏览在架房源。浏览器通过同源 HttpOnly Cookie 恢复登录状态，API 客户端也可使用 Bearer Token。

## 本地启动

### Windows 一键启动

准备 Windows 10/11、启用硬件虚拟化和 WSL 2 的 Docker Desktop（使用 Linux 容器）、Node.js 22.12+（含 npm）以及 uv。也支持 Node.js 20.19+ 的 20.x 版本。确认 `docker`、`node`、`npm`、`uv` 在 PATH 中。首次运行需要联网下载镜像、Python 3.11 和项目依赖，并完成 Docker Desktop 的首次设置。 [uv 安装说明](https://docs.astral.sh/uv/)

```powershell
git clone https://github.com/yuanshuai-coder/YuJian.git
cd YuJian
.\start-local.bat
```

也可直接双击 [start-local.bat](start-local.bat)。脚本会尝试启动 Docker Desktop，首次生成本地 `.env`，创建 MySQL、Redis、MinIO 容器，再逐个检查端口。已运行且端口映射正确的依赖容器会继续使用。占用所需端口的当前账号普通后台进程会被停止，系统服务、Docker 进程、其他用户进程和带主窗口的应用会显示 PID 并中止启动。随后脚本执行数据库迁移，启动前后端并在健康检查通过后打开浏览器。

| 入口 | 默认地址 |
| --- | --- |
| Web 页面 | [127.0.0.1:18081](http://127.0.0.1:18081/) |
| OpenAPI 文档 | [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| 健康检查 | [127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health) |

运行日志在 `.local-run/`。用 `start-local.bat -CheckOnly` 做只读预检，或用 `start-local.bat -ApiPort 18090 -WebPort 18181` 指定应用端口。`-NoBrowser` 可跳过自动打开浏览器。MySQL、Redis 和 MinIO 默认使用 `13306`、`6379`、`9000`、`9001`，数据库和文件会保存在 Docker 数据卷中。录屏前先试跑一次，提前下载所需依赖并准备演示账号和数据。 [Docker 开发指南](docker/README.md)

### 开发页面与准备账号

API 启动后，可以在另一个终端运行 Vite，修改页面时即时预览。

```powershell
cd frontend
npm ci
npm run dev
```

Vite 将 `/api` 转发到 `http://127.0.0.1:8000`。改用其他 API 端口时，在启动 Vite 前设置 `HOUSE_API_ORIGIN`。生产构建使用 `npm run build`，产物位于 `frontend/dist/`。

本地一键启动会启用开发验证码，注册时验证码自动填入。租客和房东在 Web 页面注册。运营和管理员账号由部署人员创建，CLI 会交互读取并确认至少 12 位的密码。以下手机号仅作本地示例。

```powershell
.\.venv\Scripts\python.exe -m backend.cli create-staff --role operator --phone 19000000001
.\.venv\Scripts\python.exe -m backend.cli create-staff --role admin --phone 19000000002
```

如需预填数据，在本地设置 `HOUSE_DEMO_VERIFICATION=1` 后运行 `python -m backend.cli seed-demo`。该命令会写入虚构账号、在架房源和待确认合同，请在开发数据库使用。

## 智能找房

租客可以同时提交文字和筛选条件，例如「帮我找月租 1400 左右的一室一厅」。LangGraph 先识别并复核意图，展示条件草稿并请租客确认，再逐项补齐缺失条件。系统查询在架房源，最多推荐三套。推荐理由取自公开字段，条件草稿与待回答问题可在 Redis 中恢复，有效期 24 小时。

在后端环境中配置 `DEEPSEEK_API_KEY`。初判、普通聊天及重排默认使用 `DEEPSEEK_MODEL=deepseek-flash`，复核默认使用 `DEEPSEEK_REVIEW_MODEL=deepseek-v4-pro`。修改配置后重启 API。模型不可用时仍可编辑表单并点击「按现有条件找房」。

[智能找房详细设计](docs/design/智能找房Agent详细设计.md)

租客可从房源详情点击「联系房东」，双方可从顶部「聊一聊」查看会话和未读数。每套房源和每对账号使用独立会话，支持文字、房源分享及看房申请、租赁意向、合同、账单、入住交割和退租卡片。业务卡片显示最新状态，双方可直接在对话中执行各自有权限的操作。消息沿用现有 `chat_message` 表。

租客和房东可从头像菜单进入「个人信息」，修改显示名字、头像和密码，也可提交脱敏实名认证材料供运营审核。密码修改会使旧登录失效。租客未完成认证时，合同页和聊天合同卡片会提示完善资料。

## 工程结构

请求从浏览器进入 Vite 开发代理或 Nginx，再通过同源 `/api` 到达 FastAPI。MySQL 保存业务状态，Redis 保存会话和找房上下文，MinIO 保存房源照片及认证附件。

| 路径 | 职责 |
| --- | --- |
| [frontend/](frontend/) | 原生 JavaScript、CSS 与 Vite，按业务组织页面和交互 |
| [backend/](backend/) | Python 3.11、FastAPI 和 Pydantic，路由处理 HTTP，服务编排事务和状态，仓储封装查询 |
| [backend/agents/](backend/agents/) | LangGraph 找房流程、条件解析和 DeepSeek 接入 |
| [database/](database/) · [migrations/](migrations/) | MySQL 初始化结构和 Alembic 增量迁移 |
| [docker/](docker/) · [deploy/](deploy/) | 本地依赖容器、服务器 Compose 与 Nginx 配置 |
| [tests/](tests/) · [frontend/tests/](frontend/tests/) | Python API、推荐流程及 Playwright 浏览器测试 |

**业务约定**

- 涉及公开价格或费用的修改需重新审核。审核期间继续展示上一版，审核通过后在同一事务内切换公开版本。
- 房东确认后生成正式预约。双方确认合同后生成一张覆盖整个租期的账单；当前支付、退款只登记状态，无实际资金划转。
- 拒绝意向或合同草案保留房源状态。合同结束后，实际租客可评价一次。
- 接口以 `/api` 为前缀，JSON 响应包含 `code`、`message`、`data`。列表以 `page`、`page_size` 分页，核心金额以两位小数的字符串返回。

## 测试

### 快速检查

在项目根目录使用已安装依赖的虚拟环境运行后端测试。首页 Playwright 用例可独立验证轮播、分页和响应式布局。

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
cd frontend
npm ci
npx playwright install chromium
npm run build
npm test -- home.spec.js
```

### 四身份端到端测试

为测试准备一个名称以 `house_rental_test` 开头的空 MySQL 数据库，导入 MySQL 镜像内的 `/docker-entrypoint-initdb.d/10-house-rental-schema.sql`，并为测试连接使用的账号授权。另选 Redis 逻辑库和 MinIO 测试桶。测试会写入虚构账号、房源、媒体和租赁记录。

在项目根目录启动测试专用 API。

```powershell
$env:MYSQL_DATABASE = 'house_rental_test'
$env:REDIS_DB = '9'
$env:MINIO_BUCKET = 'house-rental-test-files'
$env:HOUSE_DEMO_VERIFICATION = '1'
$env:HOUSE_PROXY_FILES = '1'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 18083
```

保持 API 运行，在另一个终端执行浏览器测试。

```powershell
$env:MYSQL_DATABASE = 'house_rental_test'
$env:HOUSE_API_ORIGIN = 'http://127.0.0.1:18083'
cd frontend
npm run build
npm test
```

已有本机 Chrome 时，可用 `CHROME_PATH` 指定可执行文件。若只运行 Python 租赁流程集成测试，在项目根目录沿用隔离环境，设置 `HOUSE_INTEGRATION=1` 后运行 `python -m pytest tests/test_rental_flow.py -q`。

## 部署

先构建前端，再将 `frontend/dist/` 发布到 Nginx。先上传带内容哈希的静态资源，再切换 `index.html`，保留上一版入口及其资源以便回滚。Nginx 负责 HTTPS、静态内容和同源 API 代理，FastAPI 在 Docker 中运行。可参考 [HTTPS 配置](deploy/public-https.conf) 和 [服务器 Compose](deploy/compose.staging.yaml)。

通过部署环境注入数据库、Redis、MinIO 及模型凭据。本地配置项见 [.env.example](.env.example)。正式环境启用安全 Cookie，并为短信验证和资金划转接入实际服务后再对外提供相应能力。调整数据库前，先备份 MySQL 和 MinIO，再在隔离环境演练恢复。

## 贡献

欢迎提交可复现的问题和小范围改动。修复缺陷时，请附复现步骤、预期和实际结果；涉及界面时可附截图。变更数据结构时，请同时提交迁移。环境文件、数据库快照、测试数据和本地构建产物应保留在开发环境。

仓库目前未附独立许可证。授权事项请联系项目维护者。
