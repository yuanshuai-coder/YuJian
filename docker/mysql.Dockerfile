ARG MYSQL_BASE_IMAGE=mysql:8.0
FROM ${MYSQL_BASE_IMAGE}

# The original project script includes a reset section. Package only its DDL.
RUN --mount=type=bind,source=database/house_rental_system.sql,target=/tmp/house-rental-schema.sql \
    { printf 'SET NAMES utf8mb4;\n'; sed -n '/^CREATE TABLE /,$p' /tmp/house-rental-schema.sql; } \
      > /docker-entrypoint-initdb.d/10-house-rental-schema.sql \
    && test "$(grep -c '^CREATE TABLE ' /docker-entrypoint-initdb.d/10-house-rental-schema.sql)" -gt 0
