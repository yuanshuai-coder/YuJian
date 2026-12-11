"""Add optional personal profiles and tenant identity review."""

from alembic import op

revision = "0003_account_profiles"
down_revision = "0002_session_epoch"


def upgrade():
    op.execute("""ALTER TABLE sys_user
        ADD display_name VARCHAR(40) NULL, ADD avatar_key VARCHAR(128) NULL""")
    op.execute("""CREATE TABLE tenant_certification (
        user_id BIGINT PRIMARY KEY,
        real_name VARCHAR(32) NOT NULL,
        id_no_mask VARCHAR(32) NOT NULL,
        cert_material_refs TEXT NOT NULL,
        cert_status TINYINT NOT NULL DEFAULT 0,
        reject_reason VARCHAR(255) NULL,
        certified_by BIGINT NULL,
        certified_at DATETIME NULL,
        KEY idx_tenant_cert_status (cert_status,user_id),
        CONSTRAINT fk_tenant_cert_user FOREIGN KEY (user_id) REFERENCES sys_user(user_id) ON DELETE CASCADE,
        CONSTRAINT fk_tenant_cert_reviewer FOREIGN KEY (certified_by) REFERENCES sys_user(user_id) ON DELETE SET NULL,
        CONSTRAINT chk_tenant_cert_status CHECK (cert_status IN (0,1,2))
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci""")


def downgrade():
    op.drop_table("tenant_certification")
    op.execute("ALTER TABLE sys_user DROP COLUMN avatar_key, DROP COLUMN display_name")
