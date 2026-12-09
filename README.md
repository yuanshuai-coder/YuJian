# 寓见房屋租赁系统

后端使用 Python 3.11、FastAPI、MySQL 8.0、Redis 和 MinIO。普通业务接口统一使用 `/api` 前缀。Swagger 的 OpenAPI 契约随代码生成。

## 工程目录

```text
backend/
  main.py          FastAPI 应用入口、异常响应和中间件
  api/             路由注册与鉴权、事务等 HTTP 依赖
  api/routers/     按账号、房源、预约、合同、账单、交割和运营拆分的路由
  schemas/         Pydantic 请求模型与字段约束
  services/        业务流程、权限校验和状态转换编排
  agents/          LangGraph 找房流程、价格意图和 DeepSeek 接入
  repositories/    跨流程复用的数据查询、操作留痕和消息写入
  infrastructure/  MySQL 连接池与事务、Redis、MinIO
  core/            环境配置、会话规则、时间和响应约定
  jobs/            预约提醒后台任务
  cli.py           员工账号、演示数据与后台任务入口
database/          Docker 首次初始化使用的 MySQL 基线
migrations/        Alembic 增量迁移
docker/            本地开发容器、镜像构建和运维说明
docs/design/       智能找房详细设计，原始 Word 和 Excel 仅保留在本地
tests/             API 基础测试和租赁流程集成测试
frontend/          基于 V7 原型的 Vite 工程和 Playwright 联调测试
deploy/            服务器联调环境的 Docker 和 Nginx 配置
scripts/           本地环境检查和启动实现
start-local.bat    Windows 一键联调入口
```

新增接口时，先选定所属业务路由和请求模型。多步事务由服务层编排，复用的数据访问放在仓储层，事务提交由 API 的数据库依赖统一处理。数据库结构变更通过 Alembic 版本交付。

服务器业务入口为 [公网 HTTPS](https://39.105.96.138/)。HTTP 首页跳转到 HTTPS。持有授权 SSH 账号的组员也可将服务器的 `127.0.0.1:18081` 转发至本机其他端口访问私有预览。服务器后端容器使用 `/opt/venv`、服务器 MySQL、Redis 和 MinIO。本地启动脚本只操作本机环境。

### 分享与归档

提交前后端源码、依赖锁文件、数据库基线、迁移、部署配置、自动化测试和技术设计。原型 V7、原始需求 Word 和数据字典 Excel 是参考资料，可通过组内文档渠道单独分享。`.env`、本地虚拟环境、数据库备份、构建产物 `frontend/dist`、缓存和测试输出保留在本机。前端素材 `frontend/public` 是构建输入，需要提交。

### 前端开发与浏览器联调

在 `frontend/` 运行 `npm ci`、`npm run dev`。开发代理默认指向 `http://127.0.0.1:8000`，可用 `HOUSE_API_ORIGIN` 覆盖。发布时先运行 `npm run build`，服务器只提供 `frontend/dist/` 中的构建产物。

### 智能找房

租客登录后打开「智能找房」。页面支持自然语言和表单条件一起提交，最多推荐三套在架房源。每条理由从房源的公开字段生成。通过 Redis 可恢复本人的找房条件和待回答问题，有效期为 24 小时。

启用模型只需在后端环境设置 `DEEPSEEK_API_KEY`。本地填入项目的 `.env` 后重启 FastAPI。联调服务器使用 `/root/rent-system/yujian-staging.env`，更新后用当前发布版本的 Compose 配置重新创建 `api` 容器。默认使用 DeepSeek Flash，兼容模型可通过 `DEEPSEEK_MODEL` 覆盖。API Key 从后端环境读取，前端只访问同源 `/api/agent/search`。

未配置 Key 时，表单筛选和基于房源数据的推荐理由仍可使用，文字框会提示当前文字无法解析。自动化测试使用模拟模型响应，真实模型在注入 Key 后可从「智能找房」页面验证。

端到端测试使用独立的 `house_rental_test*` MySQL 库、Redis 逻辑库和 MinIO 测试桶。用下面的命令（在项目根目录）启动专用测试 API，再在另一个终端继承相同的数据库环境并运行 Playwright。

```powershell
$env:MYSQL_DATABASE='house_rental_test'
$env:REDIS_DB='9'
$env:MINIO_BUCKET='house-rental-test-files'
$env:HOUSE_DEMO_VERIFICATION='1'
$env:HOUSE_PROXY_FILES='1'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 18083
```

```powershell
$env:MYSQL_DATABASE='house_rental_test'
$env:HOUSE_API_ORIGIN='http://127.0.0.1:18083'
# 有本机 Chrome 时，可设置 CHROME_PATH 为可执行文件路径。
cd frontend
npm run build
npm test
```

未设置 `CHROME_PATH` 时先运行 `npx playwright install chromium`。测试会创建虚构账号和业务单据。

## 本地启动

在 Windows 安装 Docker Desktop、uv 和 Node.js 后，双击根目录的 `start-local.bat`。脚本先检查工具和端口，然后启动本机 MySQL、Redis、MinIO，安装或更新依赖，应用数据库迁移并启动前后端。已占用的非项目端口会报错，不会停止其他进程。

- 前端默认地址 [http://127.0.0.1:18081/](http://127.0.0.1:18081/)。
- API 文档默认地址 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)。
- 日志位于 `.local-run/`。使用 `start-local.bat -CheckOnly` 仅检查，或使用 `start-local.bat -ApiPort 18090 -WebPort 18181` 更换端口。

需要逐步启动时，可在项目根目录使用 PowerShell。

```powershell
uv venv --python 3.11 .venv
uv pip sync --python .\.venv\Scripts\python.exe requirements.txt
.\docker\init-env.ps1
docker compose up -d --build --wait mysql redis minio
.\.venv\Scripts\python.exe -m alembic upgrade head
$env:HOUSE_DEMO_VERIFICATION='1'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

接口文档在 [Swagger UI](http://127.0.0.1:8000/docs)，健康检查在 [应用健康接口](http://127.0.0.1:8000/api/health)。模拟验证码开关适用于教学演示，接口会直接返回验证码。后端使用 `.env` 中的数据库、Redis 和 MinIO 凭据。容器端口、镜像及备份见 [Docker 开发环境](docker/README.md)。

运营和管理员账号由部署人员创建，命令会交互读取密码。以下手机号为示例。

```powershell
.\.venv\Scripts\python.exe -m backend.cli create-staff --role operator --phone 19000000001
.\.venv\Scripts\python.exe -m backend.cli create-staff --role admin --phone 19000000002
.\.venv\Scripts\python.exe -m backend.cli seed-demo
.\.venv\Scripts\python.exe -m backend.cli send-reminders --watch
```

最后一条命令在独立终端运行，按分钟扫描到期提醒。省略 `--watch` 可执行一次。需要常驻时，由部署服务管理进程。后台停机期间已经错过的提醒不会补发到已经开始的预约。

`seed-demo` 是可选命令，需启用模拟验证码开关，会交互读取两个虚构账号的共同演示密码，并写入一套在架房源和一份待确认合同。

## 联调约定

- 注册、登录、求租档案、房东认证与人工审批独立授权。浏览器通过同源 HttpOnly Cookie 恢复登录，独立 API 客户端可继续使用 `Authorization: Bearer <token>`。Redis 会话空闲 30 分钟过期。使用 HTTPS 部署时设置 `HOUSE_SESSION_COOKIE_SECURE=1`。
- 房源编辑用 `PUT /api/me/listings/{listing_id}` 提交完整待审版本。审核人员用 `revision_no` 确认具体版本。公开版价格、费用及图片在同一个数据库事务内切换。附件上传返回对象键，获取走 `/api/files/{key}` 鉴权后跳转短期链接。
- 筛选和收藏用例独立于 Agent。预约起止时间须带时区偏移，后端保存 UTC。正式预约在房东同意后落库。同一房源的确认、改期和取消通过房源行锁串行处理。
- 接受意向时保存费用快照。草案修订创建新版本，双方确认后生成一张租赁账单。模拟支付按合同整个租期一次结算。同一账单重试返回原结果。拒绝草案或意向保留房源原状态。
- 退租按房东验收、租客核对、房东模拟退款的顺序办理；押金退清后合同结束并保持房源下架，房东可以再上架。评价由实际租客在合同结束后提交，每合同限一次。
- 通用 JSON 响应包含 `code`、`message` 和 `data`。分页参数为 `page`、`page_size`。金额在核心房源、合同和账单接口中使用两位小数字符串。接口的日期时间使用 ISO 8601。
- 站内消息、房源协商、公告、工单、举报处理、汇总 CSV 和管理员参数接口均可通过 Swagger 联调。智能体找房、合同解读、智能客服、智能审核和会话质检留到后续阶段。

## 验证

`python -m pytest tests -q` 运行 API 基础测试。完整租赁流程测试使用独立的 `house_rental_test*` 数据库、Redis 逻辑库和测试文件桶。用同一建表镜像在空测试库完成初始化，再用以下环境变量执行迁移和测试。

```powershell
$env:MYSQL_DATABASE='house_rental_test'
$env:REDIS_DB='15'
$env:MINIO_BUCKET='house-rental-test-files'
$env:HOUSE_INTEGRATION='1'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest tests -q
```

集成测试会写入虚构账号、房源、媒体和租赁记录。首次上线前，在独立环境验证 MySQL 快照恢复和 MinIO 对象迁移。
