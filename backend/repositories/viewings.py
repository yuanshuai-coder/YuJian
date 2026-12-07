from backend.core.responses import require
from backend.infrastructure.database import one


def viewing(db, appt_id):
    row = one(db, """SELECT a.*, t.user_id AS tenant_user_id FROM viewing_appointment a
              JOIN tenant_profile t USING(tenant_id) WHERE appt_id=:id""", id=appt_id)
    require(row, 404, "预约不存在")
    return row
