"""SQL queries for sPrint, written with text() and named parameters."""

from sqlalchemy import text

from models import Ticket, db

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
           t.created_at,
           COALESCE(
               t.status = 'waiting'
               AND t.created_at < now() - (
                   SELECT AVG(called_at - created_at)
                   FROM tickets
                   WHERE called_at IS NOT NULL
               ),
               false
           ) AS waiting_long
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    LEFT JOIN operators o ON o.id = t.operator_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")

WAITING_LIST_SQLITE = text("""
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
           t.created_at,
           COALESCE(
               t.status = 'waiting'
               AND (julianday('now') - julianday(t.created_at)) > (
                   SELECT AVG(julianday(called_at) - julianday(created_at))
                   FROM tickets
                   WHERE called_at IS NOT NULL
               ),
               0
           ) AS waiting_long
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

DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date      AS day,
               COUNT(*)                                          AS joined,
               COUNT(*) FILTER (WHERE status = 'served')         AS served,
               COUNT(*) FILTER (WHERE status = 'no-show')        AS no_show,
               COUNT(*) FILTER (WHERE status = 'unreadable')     AS unreadable,
               COUNT(*) FILTER (WHERE status = 'left')           AS left_queue
        FROM tickets
        GROUP BY 1
    )
    SELECT day,
           joined,
           served,
           no_show,
           unreadable,
           left_queue,
           ROUND(100.0 * served / NULLIF(joined, 0), 1) AS served_pct
    FROM daily
    ORDER BY day DESC
    LIMIT 7
""")

SERVICES_TODAY = text("""
    SELECT s.id,
           s.name,
           s.is_active,
           COUNT(t.id)                     AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.id, s.name, s.is_active
    ORDER BY tickets DESC, s.name
""")

# Kuya Jun's persona report (from Week 4 reflection):
# How many students leave or no-show before being served, grouped by service and day.
ABANDONMENT_BY_SERVICE = text("""
    WITH service_daily AS (
        SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date          AS day,
               s.name                                                   AS service,
               COUNT(*)                                                 AS total_tickets,
               COUNT(*) FILTER (WHERE t.status = 'left')                AS left_queue,
               COUNT(*) FILTER (WHERE t.status = 'no-show')             AS no_show,
               COUNT(*) FILTER (WHERE t.status IN ('left', 'no-show'))  AS abandoned
        FROM tickets t
        JOIN services s ON s.id = t.service_id
        GROUP BY 1, s.name
        HAVING COUNT(*) FILTER (WHERE t.status IN ('left', 'no-show')) > 0
    )
    SELECT day,
           service,
           total_tickets,
           left_queue,
           no_show,
           abandoned,
           ROUND(100.0 * abandoned / NULLIF(total_tickets, 0), 1) AS abandoned_pct
    FROM service_daily
    ORDER BY day DESC, abandoned DESC, service
    LIMIT 14
""")


def waiting_list(service_id=None):
    """Return active ('waiting' and 'called') tickets with service and operator names."""
    query = WAITING_LIST if db.engine.dialect.name == "postgresql" else WAITING_LIST_SQLITE
    return db.session.execute(query, {"service_id": service_id}).mappings().all()


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


def daily_summary():
    """Return the last 7 Manila-time days with joined, outcome counts, and served %."""
    return db.session.execute(DAILY_SUMMARY).mappings().all()


def services_today():
    """Return all services with today's ticket count and average wait interval."""
    return db.session.execute(SERVICES_TODAY).mappings().all()


def abandonment_by_service():
    """Return per-service, per-day left and no-show counts for Kuya Jun's report."""
    return db.session.execute(ABANDONMENT_BY_SERVICE).mappings().all()


def call_next(service_id=None, operator_id=None):
    """Call the oldest waiting ticket safely using FOR UPDATE SKIP LOCKED.

    Two operators calling next at the same moment lock distinct rows and
    never receive the same ticket.
    """
    stmt = db.select(Ticket).where(Ticket.status == "waiting")
    if service_id is not None:
        stmt = stmt.where(Ticket.service_id == service_id)
    stmt = (
        stmt.order_by(Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    ticket = db.session.scalars(stmt).first()
    if ticket is None:
        return None
    ticket.status = "called"
    ticket.called_at = db.func.now()
    if operator_id is not None:
        ticket.operator_id = operator_id
    db.session.commit()
    return ticket
