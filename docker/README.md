# 房屋租赁系统开发环境

在项目根目录运行以下 Windows PowerShell 命令。初始化脚本会为本机生成独立的 `.env` 凭据。已有文件时会直接复用。

```powershell
.\docker\init-env.ps1
docker compose up -d --build --wait --wait-timeout 180 mysql redis minio
docker compose ps
```

| 服务 | 本机地址 | 容器网络地址 |
| --- | --- | --- |
| MySQL | 127.0.0.1:13306 | mysql:3306 |
| Redis | 127.0.0.1:6379 | redis:6379 |
| MinIO S3 | http://127.0.0.1:9000 | http://minio:9000 |
| MinIO 控制台 | http://127.0.0.1:9001 | http://minio:9001 |

MySQL 数据库名为 `house_rental_system`，应用账号为 `house_app`。端口可在 `.env` 中设置。Docker Desktop 无法下载镜像、且本机已有对应缓存时，可在当前 PowerShell 窗口使用以下开发环境配置。

```powershell
$env:MYSQL_BASE_IMAGE = 'mysql:8.0.36'
$env:HOUSE_REDIS_IMAGE = 'redis:7.2-alpine'
$env:HOUSE_MINIO_IMAGE = 'minio/minio:RELEASE.2023-03-20T20-16-18Z'
docker compose up -d --build --pull never --wait --wait-timeout 180 mysql redis minio
```

## 发布和小组同步

本机镜像仓库用于验证镜像流转，监听 `127.0.0.1:5000`，组员无法从其他机器访问。

```powershell
docker compose --profile registry up -d registry
docker tag house-rental-mysql:schema-baseline-v1 127.0.0.1:5000/house-rental/mysql:schema-baseline-v1
docker push 127.0.0.1:5000/house-rental/mysql:schema-baseline-v1
docker pull 127.0.0.1:5000/house-rental/mysql:schema-baseline-v1
```

当前开发机通过 [CNCF Distribution v3.0.0 官方发布页](https://github.com/distribution/distribution/releases/tag/v3.0.0) 获取 Linux amd64 发布包来启动仓库。若需复现，将 `registry_3.0.0_linux_amd64.tar.gz` 下载到 `.registry-cache/` 并核对 SHA-256 为 `61c9a2c0d5981a78482025b6b69728521fbc78506d68b223d4a2eb825de5ca3d`，再运行 `docker build -f docker/registry.Dockerfile -t house-rental-registry:3.0.0-local .`，并在本机 `.env` 设置 `HOUSE_REGISTRY_IMAGE=house-rental-registry:3.0.0-local`。

小组共享使用具备访问控制的私有镜像仓库。发布者用组内仓库的完整镜像地址打标签并推送。组员拿到 Compose 配置后，在 `.env` 设置 `HOUSE_MYSQL_IMAGE` 为该地址，再运行 `docker compose pull mysql redis minio` 和 `docker compose up -d --no-build --wait mysql redis minio`。发布时记录镜像摘要。镜像包含数据库初始化结构。教学演示数据应通过独立的虚构数据脚本分发，数据库记录、MinIO 对象和环境凭据各自通过对应渠道管理。

## 数据库结构和备份

MySQL 镜像只在空数据卷上运行 [初始化 SQL](../database/house_rental_system.sql)。当前版本提供原设计的 20 张表。后续业务调整通过 Alembic 迁移应用到已有数据库。部署前先备份，在隔离环境恢复并验证业务记录，再应用迁移。线上凭据通过部署环境注入。

下面的命令导出本机 MySQL 的 InnoDB 一致性快照。使用不重复的文件名保留历史版本。导出文件包含业务数据，应放进受控备份存储。

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
$backupFile = "backups/house-rental-$(Get-Date -Format 'yyyyMMdd-HHmmss').sql"
docker compose exec -T mysql sh -ec 'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump -h 127.0.0.1 -u "$MYSQL_USER" --single-transaction --no-tablespaces --skip-add-drop-table "$MYSQL_DATABASE" --result-file=/tmp/house-rental-backup.sql'
if ($LASTEXITCODE -ne 0) { throw 'MySQL backup failed.' }
docker compose cp mysql:/tmp/house-rental-backup.sql $backupFile
if ($LASTEXITCODE -ne 0) { throw 'Copying the MySQL backup failed.' }
```

把快照恢复到同版本的空库进行演练，核对表数、关键业务记录和附件引用。需要跨环境迁移时，在停止业务写入的窗口做最终 MySQL 快照和 MinIO 对象备份，并同步校验两者。Redis 会话和缓存由目标环境重新生成。

- [MySQL 镜像初始化说明](https://hub.docker.com/_/mysql)
- [Docker 数据卷](https://docs.docker.com/engine/storage/volumes/)
- [OCI 镜像仓库部署](https://distribution.github.io/distribution/about/deploying/)
