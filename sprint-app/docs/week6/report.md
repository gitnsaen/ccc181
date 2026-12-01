# sPrint Week 6 Report

## Title details

- **Application:** sPrint — Campus Print Shop Queue Management System
- **Setting:** University Student Center Copy & Document Shop
- **Student:** Sean Jric B. Gabor
- **Student ID:** 2024-0819
- **Section:** CS3B
- **Date:** December 1, 2026
- **Pull request:** [#11 — Week 6: queries, reports and REST API for sPrint](https://github.com/gitnsaen/ccc181/pull/11) (open; merge pending).

## Plan

Part 1 planned the data questions and versioned API resources before implementation. The query plan includes the staff dashboard join, a per-service queue position, daily and service reports, the waiting-long scalar subquery, and Kuya Jun's abandonment report. The API covers services, tickets, call-next, and sPrint's operators resource.

- [Week 6 query and endpoint plan](plan.md)
- [REST API reference](../api.md)

## Queries

Full production SQL is recorded in [queries.md](queries.md); the excerpts below show each query's essential operations. Screenshots captured from the running app are linked below:

| Query and SQL pattern | Requirement | App evidence to add |
|---|---|---|
| Staff queue and waiting-long subquery: `tickets JOIN services LEFT JOIN operators`, filtered to `waiting`/`called`, ordered by `created_at, id`; `waiting_long` compares ticket age with `(SELECT AVG(called_at - created_at) FROM tickets WHERE called_at IS NOT NULL)`. | FR-08, FR-09 | `screenshots/staff-dashboard.png` — show queue rows and a Waiting long badge if present. |
| Position: `ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id)` and `COUNT(*) OVER (PARTITION BY service_id)` in CTE `line`, selecting the requested ticket outside the CTE. | FR-05, FR-06 | `screenshots/my-place.png` — show a ticket's position and total in line. |
| Daily report: Manila-local date, grouped by day; `COUNT(*) FILTER (WHERE status = ...)` in CTE `daily`; served percentage calculated using `100.0 * served / NULLIF(joined, 0)`. | FR-16 | `screenshots/reports.png` — include the daily summary table. |
| Today by service: `services LEFT JOIN tickets` with today's date condition in `ON`; `COUNT(t.id)` and `AVG(t.called_at - t.created_at)`, grouped by service. | FR-09, FR-14, FR-16 | Use the same `screenshots/reports.png`; ensure zero-ticket services are visible. |
| Kuya Jun's persona report: join tickets to services, group by Manila-local day and service, use filtered counts for `left` and `no-show`, and `HAVING` abandoned count > 0. | FR-07, FR-11, FR-16 | Use the same `screenshots/reports.png`; include the abandonment table. |

![Staff dashboard showing the joined queue and waiting-long badge](screenshots/staff-dashboard.png)

![My Place showing the per-service window-function position](screenshots/my-place.png)

![Reports page showing the daily, service, and abandonment reports](screenshots/reports.png)

### Representative SQL

```sql
-- Staff queue joins and waiting-long scalar subquery
SELECT t.id, t.ticket_number, s.name AS service, o.name AS operator_name,
       t.status, t.created_at,
       COALESCE(
           t.status = 'waiting'
           AND t.created_at < now() - (
               SELECT AVG(called_at - created_at)
               FROM tickets WHERE called_at IS NOT NULL
           ),
           false
       ) AS waiting_long
FROM tickets t
JOIN services s ON s.id = t.service_id
LEFT JOIN operators o ON o.id = t.operator_id
WHERE t.status IN ('waiting', 'called')
ORDER BY t.created_at, t.id;
```

```sql
-- Queue position, calculated independently per service
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
           COUNT(*) OVER (PARTITION BY service_id) AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id;
```

```sql
-- Daily summary
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*) AS joined,
           COUNT(*) FILTER (WHERE status = 'served') AS served,
           COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
           COUNT(*) FILTER (WHERE status = 'unreadable') AS unreadable,
           COUNT(*) FILTER (WHERE status = 'left') AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, unreadable, left_queue,
       ROUND(100.0 * served / NULLIF(joined, 0), 1) AS served_pct
FROM daily ORDER BY day DESC LIMIT 7;
```

```sql
-- Today by service, preserving services with no tickets
SELECT s.name, COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
  ON t.service_id = s.id
 AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
     = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.id, s.name, s.is_active
ORDER BY tickets DESC, s.name;
```

```sql
-- Kuya Jun's abandonment and no-show report
WITH service_daily AS (
    SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           s.name AS service,
           COUNT(*) AS total_tickets,
           COUNT(*) FILTER (WHERE t.status = 'left') AS left_queue,
           COUNT(*) FILTER (WHERE t.status = 'no-show') AS no_show,
           COUNT(*) FILTER (WHERE t.status IN ('left', 'no-show')) AS abandoned
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    GROUP BY 1, s.name
    HAVING COUNT(*) FILTER (WHERE t.status IN ('left', 'no-show')) > 0
)
SELECT day, service, total_tickets, left_queue, no_show, abandoned,
       ROUND(100.0 * abandoned / NULLIF(total_tickets, 0), 1) AS abandoned_pct
FROM service_daily
ORDER BY day DESC, abandoned DESC, service
LIMIT 14;
```

## Correctness

The five-ticket hand-check recorded in [queries.md](queries.md) matches the expected result:

| Query | Expected | Actual | Match |
|---|---|---|---|
| Daily summary | joined 5, served 2, no-show 0, unreadable 0, left 1, served rate 40.0% | joined 5, served 2, no-show 0, unreadable 0, left 1, served rate 40.0% | Yes |
| Today by service | Document Printing 4; Thesis Binding 1; Poster Plotting 0; Scanning 0 | Document Printing 4; Thesis Binding 1; Poster Plotting 0; Scanning 0 | Yes |
| Abandonment report | Document Printing: total 4, left 1, no-show 0, abandoned 1, 25.0% | Document Printing: total 4, left 1, no-show 0, abandoned 1, 25.0% | Yes |

## Concurrency

The two-terminal test is documented in [concurrency.md](concurrency.md). With plain `FOR UPDATE`, Terminal 2 waits on the locked row. With `FOR UPDATE SKIP LOCKED`, Terminal 2 returns the next waiting row instead. In sPrint this protects two staff members calling next concurrently; the unique identity and ticket-number constraint separately protect simultaneous ticket creation.

## Performance

With 200,006 development tickets, the before plan used `Parallel Seq Scan` and took **61.331 ms**. After adding `ix_tickets_waiting`, the warm-cache plan used `Bitmap Index Scan on ix_tickets_waiting` and took **7.324 ms**. The first cold-cache run took 240.940 ms; the comparison and full plans are in [performance.md](performance.md).

## API

| Method | Path | Success | Main errors |
|---|---|---:|---|
| GET | `/api/v1/services` | 200 | — |
| GET | `/api/v1/tickets` | 200 | 400 |
| POST | `/api/v1/tickets` | 201 | 400, 409, 422 |
| GET | `/api/v1/tickets/{ticket_id}` | 200 | 404 |
| PATCH | `/api/v1/tickets/{ticket_id}` | 200 | 400, 404, 409, 422 |
| DELETE | `/api/v1/tickets/{ticket_id}` | 204 | 404, 409 |
| POST | `/api/v1/services/{service_id}/call-next` | 200 | 404, 409 |
| GET | `/api/v1/operators` | 200 | 400 |
| POST | `/api/v1/operators` | 201 | 400, 409, 422 |
| GET | `/api/v1/operators/{operator_id}` | 200 | 404 |
| PATCH | `/api/v1/operators/{operator_id}` | 200 | 400, 404, 409, 422 |

The complete contract and examples are in [api.md](../api.md).

The following live API responses were captured in the browser: active-service list (**200**) and missing-ticket error (**404**).

![API success response: GET /api/v1/services](screenshots/api-success.png)

![API error response: GET /api/v1/tickets/999999](screenshots/api-error.png)

## Tests

The Postman Collection Runner evidence is below. The latest exported run contains 23 requests and 41 passing assertions with zero failures. The machine-readable export is [sPrint REST API.postman_test_run.json](sPrint%20REST%20API.postman_test_run.json).

![Postman Collection Runner: 41 passing assertions, zero failures](screenshots/postman-collection-runner.png)

The automated Python suite also passed: **26 passed, 7 subtests passed**.

## Reflection

The hardest part was coordinating database behavior across SQL reporting, locking, and API routes while keeping status and validation rules consistent. Before the Flutter app consumes this API, I would add authentication and authorization for operator actions; currently staff routes are intentionally open for this course build.

## Declaration

Gemini was used to structure the workflow and Github Copilot was used as a coding assistant. Week 5 and Week 6 lecture PDFs and `hw6_queue_app_api.md` were used as course references.

## Submission Readiness

- [x] Add application screenshots for the staff dashboard, My Place, reports page, API success, and API error.
- [x] Add the open PR URL in Title details.
- [ ] Merge PR #11 into `main`, tag it `week6`, verify the tagged report in a private browser, and submit its URL on MOLE.
