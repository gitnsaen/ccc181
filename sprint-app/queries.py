"""SQL queries for sPrint, written with text() and named parameters."""

from sqlalchemy import text

from models import db

WAITING_LIST = text("""
    SELECT t.id,
           t.ticket_number,
           t.name,
           t.email,
           t.student_id,
           t.service_id,
           s.name  AS service,
           t.operator_id,
           o.name  AS operator_name,
           t.sent_via,
           t.doc_name,
           t.pages,
           t.pages_type,
           t.pages_range,
           t.print_type,
           t.paper_size,
           t.is_rush,
           t.status,
           t.created_at
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    LEFT JOIN operators o ON o.id = t.operator_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")

POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (
                   PARTITION BY service_id
                   ORDER BY created_at, id
               ) AS position,
               COUNT(*) OVER (PARTITION BY service_id) AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line
    FROM line
    WHERE id = :ticket_id
""")


def waiting_list(service_id=None):
    """Return active ('waiting' and 'called') tickets with service and operator names."""
    return db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings().all()


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)
