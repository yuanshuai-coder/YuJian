from alembic import context

from backend.infrastructure.database import engine


if context.is_offline_mode():
    raise RuntimeError("数据库迁移需在线执行")

with engine().connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
