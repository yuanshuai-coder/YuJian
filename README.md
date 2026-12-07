# 寓见房屋租赁后端

后端使用 Python 3.11、FastAPI、MySQL 8.0、Redis 和 MinIO。普通业务接口统一使用 `/api` 前缀。Swagger 的 OpenAPI 契约随代码生成。

## 工程目录

```text
backend/
  main.py          FastAPI 应用入口、异常响应和中间件
  api/             路由注册与鉴权、事务等 HTTP 依赖
  api/routers/     按账号、房源、预约、合同、账单、交割和运营拆分的路由
  schemas/         Pydantic 请求模型与字段约束
  services/        业务流程、权限校验和状态转换编排
  repositories/    跨流程复用的数据查询、操作留痕和消息写入
  infrastructure/  MySQL 连接池与事务、Redis、MinIO
  core/            环境配置、会话规则、时间和响应约定
  jobs/            预约提醒后台任务
  cli.py           员工账号、演示数据与后台任务入口
database/          Docker 首次初始化使用的 MySQL 基线
migrations/        Alembic 增量迁移
docker/            本地开发容器、镜像构建和运维说明
docs/design/       原始需求、概要设计、数据库数据字典
tests/             API 基础测试和租赁流程集成测试
```

新增接口时，先选定所属业务路由和请求模型。多步事务由服务层编排，复用的数据访问放在仓储层，事务提交由 API 的数据库依赖统一处理。数据库结构变更通过 Alembic 版本交付。

## 本地启动

在项目根目录使用 PowerShell。机器已有虚拟环境时，可从安装依赖开始。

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

- 注册、登录、求租档案、房东认证与人工审批独立授权。成功登录后使用 `Authorization: Bearer <token>`，Redis 会话空闲 30 分钟过期。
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
