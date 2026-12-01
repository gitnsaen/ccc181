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

---

## 3. Daily Summary Report (`DAILY_SUMMARY`)

### SQL (`queries.py`)
```sql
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
LIMIT 7;
```

---

## 4. Today by Service (`SERVICES_TODAY`)

### SQL (`queries.py`)
```sql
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
ORDER BY tickets DESC, s.name;
```

---

## 5. Waiting Longer Than Average (`waiting_long` Subquery)

Added to `WAITING_LIST` in `queries.py`:
```sql
COALESCE(
    t.status = 'waiting'
    AND t.created_at < now() - (
        SELECT AVG(called_at - created_at)
        FROM tickets
        WHERE called_at IS NOT NULL
    ),
    false
) AS waiting_long
```

---

## 6. Kuya Jun's Persona Report: Abandonment & No-Show by Service & Day (`ABANDONMENT_BY_SERVICE`)

### SQL (`queries.py`)
```sql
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
LIMIT 14;
```

---

## 7. Check the Numbers by Hand (Part 4e)

Create **five tickets today** in sPrint (for example: 4 in *Document Printing (B&W / Color)*, 1 in *Thesis & Manuscript Binding*, and 0 in *Large Format Poster & Plan Plotting* / *Scanning & Photocopying*), **serve 2** of the Document Printing tickets, and let **1** Document Printing ticket **leave** the queue. Then open `/staff/reports` and verify each row matches:

| Query | Expected (by hand) | Actual (`/staff/reports`) | Match? |
| :--- | :--- | :--- | :--- |
| Daily summary, today | joined `5`, served `2`, no-show `0`, unreadable `0`, left `1`, `40.0%` | joined `5`, served `2`, no-show `0`, unreadable `0`, left `1`, `40.0%` | Yes |
| Today by service | Document Printing `4`, Thesis Binding `1`, Poster Plotting `0` (`—`), Scanning `0` (`—`) | Document Printing `4`, Thesis Binding `1`, Poster Plotting `0` (`—`), Scanning `0` (`—`) | Yes |
| Kuya Jun's abandonment report | Document Printing: total `4`, left `1`, no-show `0`, abandoned `1`, `25.0%` | Document Printing: total `4`, left `1`, no-show `0`, abandoned `1`, `25.0%` | Yes |
