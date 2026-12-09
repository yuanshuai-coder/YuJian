#!/usr/bin/env bash
set -euo pipefail

project=/root/rent-system
release=$(cd "$(dirname "$0")/.." && pwd -P)
case "$release" in "$project"/releases/*) ;; *) exit 2 ;; esac
settings="$project/yujian-staging.env"
frontend="$release/frontend/dist"
test -f "$frontend/index.html" && test -d "$frontend/assets"

if [ ! -f "$settings" ]; then
    umask 077
    mysql_password=$(openssl rand -hex 24)
    redis_password=$(openssl rand -hex 24)
    minio_password=$(openssl rand -hex 24)
    mysql_root() {
        docker exec -i rent-mysql sh -ec 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot'
    }
    printf "CREATE USER 'yujian_app'@'%%' IDENTIFIED BY '%s'; GRANT SELECT,INSERT,UPDATE,DELETE ON \`rent_db\`.* TO 'yujian_app'@'%%';\n" "$mysql_password" | mysql_root
    printf '%s\n' 'MYSQL_HOST=rent-mysql' 'MYSQL_PORT=3306' 'MYSQL_DATABASE=rent_db' 'MYSQL_USER=yujian_app' \
        "MYSQL_PASSWORD=$mysql_password" 'REDIS_HOST=redis' 'REDIS_PORT=6379' "REDIS_PASSWORD=$redis_password" \
        'MINIO_ENDPOINT=minio:9000' 'MINIO_ROOT_USER=yujian_staging' "MINIO_ROOT_PASSWORD=$minio_password" \
        'MINIO_BUCKET=house-rental-files' 'HOUSE_DEMO_VERIFICATION=1' 'HOUSE_PROXY_FILES=1' > "$settings"
fi

compose=(docker compose -f "$release/deploy/compose.staging.yaml")
if [ -n "${YUJIAN_MINIO_IMAGE:-}" ]; then
    "${compose[@]}" --profile media up -d --build --wait --wait-timeout 120
else
    "${compose[@]}" up -d --build --wait --wait-timeout 120
fi

backup="$release/nginx-backup"
mkdir -m 700 "$backup"
cp -a "$project/nginx/conf.d/rent.conf" "$backup/rent.conf"
cp -a "$project/dist/." "$backup/dist/"
cp -a "$frontend/assets" "$project/dist/"
cp "$release/deploy/public.conf" "$project/nginx/conf.d/rent.conf"
if ! docker exec rent-nginx nginx -t || ! docker exec rent-nginx nginx -s reload; then
    cp "$backup/rent.conf" "$project/nginx/conf.d/rent.conf"
    docker exec rent-nginx nginx -s reload
    exit 1
fi
install -m 644 "$frontend/index.html" "$project/dist/index.html"
