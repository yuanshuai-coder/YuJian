"""Expand the shipped MySQL baseline for the confirmed backend rules."""

from alembic import op
from sqlalchemy import inspect

revision = "0001_backend"
down_revision = None


def upgrade():
    db = op.get_bind()
    tables = set(inspect(db).get_table_names())
    expected = {"sys_user", "house_listing", "listing_audit", "listing_media",
                "rental_intent", "lease_contract", "rental_bill", "viewing_appointment", "operation_log"}
    if not expected <= tables:
        raise RuntimeError("请先用 Docker 初始化数据库基线")
    op.execute("""ALTER TABLE house_listing
        ADD other_fee DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK (other_fee >= 0),
        ADD pending_revision JSON NULL,
        ADD revision_no INTEGER NOT NULL DEFAULT 0,
        ADD approved_revision INTEGER NULL""")
    op.execute("""UPDATE house_listing SET approved_revision=0
                  WHERE status IN ('listed','rented') OR
                  EXISTS (SELECT 1 FROM listing_audit a WHERE a.listing_id=house_listing.listing_id
                          AND a.audit_action='approve')""")
    op.execute("""ALTER TABLE lease_contract
        ADD other_fee DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK (other_fee >= 0),
        ADD lease_months SMALLINT NULL""")
    op.execute("""UPDATE lease_contract c JOIN rental_intent i ON i.intent_id=c.intent_id
                  SET c.lease_months=i.lease_months""")
    op.execute("""ALTER TABLE rental_bill ADD checkout_ack_at DATETIME NULL,
        ADD checkout_dispute VARCHAR(500) NULL, ADD deduction_reason VARCHAR(500) NULL""")
    op.execute("""ALTER TABLE rental_intent DROP CHECK chk2_rental_intent,
        ADD CONSTRAINT chk_intent_status CHECK (status IN ('pending','accepted','rejected','closed','withdrawn'))""")
    op.execute("""ALTER TABLE viewing_appointment DROP INDEX uk_viewing_appointment_listing_id_start_time_end_time,
        ADD INDEX idx_appointment_time (listing_id,status,start_time,end_time)""")
    op.execute("""CREATE TABLE support_ticket (
        ticket_id BIGINT PRIMARY KEY AUTO_INCREMENT,
        user_id BIGINT NOT NULL REFERENCES sys_user(user_id),
        subject VARCHAR(120) NOT NULL,
        content TEXT NOT NULL,
        reply TEXT NULL,
        handled_by BIGINT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        handled_at DATETIME NULL,
        INDEX idx_support_user (user_id,ticket_id),
        FOREIGN KEY (user_id) REFERENCES sys_user(user_id),
        FOREIGN KEY (handled_by) REFERENCES sys_user(user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    op.execute("""CREATE TABLE appointment_reminder (
        appt_id BIGINT NOT NULL,
        start_time DATETIME NOT NULL,
        lead_hours TINYINT NOT NULL,
        PRIMARY KEY (appt_id,start_time,lead_hours),
        FOREIGN KEY (appt_id) REFERENCES viewing_appointment(appt_id)
    ) ENGINE=InnoDB""")
    op.execute("""INSERT INTO system_config(config_key,config_value,value_type,description,min_value,max_value)
      VALUES ('appointment_cancel_hours','4','integer','临近取消阈值（小时）',0,48),
             ('upload_limit_mb','5','integer','上传大小限制（MB）',1,20),
             ('announcement_max_pinned','3','integer','公告置顶上限',0,3)
      ON DUPLICATE KEY UPDATE config_key=system_config.config_key""")


def downgrade():
    raise RuntimeError("此迁移包含业务数据。请通过已验证的迁移前快照执行回滚")
