from datetime import UTC, datetime, timedelta

from backend.infrastructure.database import all_rows, engine, run
from backend.repositories.listings import listing_row
from backend.repositories.messages import notice
from backend.repositories.viewings import viewing


def send_reminders():
    for lead, condition in ((24, "a.start_time>UTC_TIMESTAMP()+INTERVAL 2 HOUR"), (2, "1=1")):
        with engine().begin() as db:
            candidates = all_rows(db, f"""SELECT a.appt_id,a.listing_id FROM viewing_appointment a
                  WHERE a.status='booked' AND a.start_time>UTC_TIMESTAMP() AND {condition}
                  AND a.start_time<=UTC_TIMESTAMP()+INTERVAL :lead HOUR
                  AND NOT EXISTS (SELECT 1 FROM appointment_reminder r WHERE r.appt_id=a.appt_id
                                    AND r.start_time=a.start_time AND r.lead_hours=:lead)
                  ORDER BY a.listing_id,a.appt_id LIMIT 100""", lead=lead)
            for candidate in candidates:
                row = listing_row(db, candidate["listing_id"], lock=True)
                appt = viewing(db, candidate["appt_id"])
                remaining = appt["start_time"] - datetime.now(UTC).replace(tzinfo=None)
                cutoff = timedelta(hours=2) if lead == 24 else timedelta()
                if appt["status"] != "booked" or not cutoff < remaining <= timedelta(hours=lead):
                    continue
                result = run(db, """INSERT IGNORE INTO appointment_reminder(appt_id,start_time,lead_hours)
                                     VALUES (:id,:start,:lead)""",
                             id=appt["appt_id"], start=appt["start_time"], lead=lead)
                if result.rowcount:
                    for uid in (appt["tenant_user_id"], row["owner_user_id"]):
                        notice(db, uid, "appointment", appt["appt_id"], "看房时间临近")
