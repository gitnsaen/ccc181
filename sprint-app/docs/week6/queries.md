# Week 6 Queries & Verification (`sPrint`)

## 1. Staff Dashboard Join (`WAITING_LIST`)

### SQL (`queries.py`)
```sql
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
ORDER BY t.created_at, t.id;
```

### `SQLALCHEMY_ECHO=1` SELECT Statement Count (4 Test Tickets Across 2 Services)
- **Before (Week 4 ORM route):** **3 `SELECT` statements** per `GET /staff` request (`SELECT ... FROM tickets` for active queue, `SELECT ... FROM tickets ... LIMIT 1` for `next_ticket`, plus `SELECT ... FROM services` for the filter dropdown—and any uncached per-row relationship like `t.operator` would trigger an extra `SELECT` per ticket, the N+1 pattern).
- **After (`waiting_list` join):** **2 `SELECT` statements** total per `GET /staff` request:
  1. **1 query** (`WAITING_LIST`) fetching all active tickets with `services.name` and `operators.name` already joined (and `next_ticket` derived in Python from `queue`).
  2. **1 query** (`all_services()`) populating the service filter dropdown.

### Row-Count Parity Check (`psql`)
Verify in PostgreSQL that the 3-table join neither drops nor duplicates rows:
```sql
SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');
```
- **Expected:** Matches the total ticket count shown in the `/staff` dashboard caption (`Showing all N tickets`).
- **Why it holds:** Every ticket has a required `service_id` (`NOT NULL`, `INNER JOIN services`), and `operators` is joined via `LEFT JOIN` so tickets with `operator_id IS NULL` are never dropped.

---

## 2. Queue Position Window Function (`POSITION`)

### SQL (`queries.py`)
```sql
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
WHERE id = :ticket_id;
```

- **Why a CTE:** SQL evaluates `WHERE` before window functions; numbering all `waiting` tickets inside `line` first prevents `WHERE id = :ticket_id` from turning every ticket into position `1 of 1`.
- **Per-service & FIFO:** `PARTITION BY service_id` keeps each service's line independent, and `ORDER BY created_at, id` breaks timestamp ties deterministically.
