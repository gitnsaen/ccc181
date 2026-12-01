# Week 6 Plan: Advanced Queries & REST API (`sPrint`)

This plan defines the database questions and REST API endpoints for **sPrint** (University Student Center Copy & Document Shop) before implementation, aligning with `docs/requirements.md` and the Week 3 personas ([Sammy Bautista](../week3/personas.md#sammy-bautista-the-person-waiting) and [Kuya Jun Ramos](../week3/personas.md#kuya-jun-nestor-ramos-the-staff-member)).

---

## 1a. The Questions Our App Asks

| Question | Who asks | Requirement | Kind of query |
| :--- | :--- | :--- | :--- |
| Who is waiting or called, with their service name, document reference, rush flag, and assigned operator? | Staff (Kuya Jun Ramos) | FR-08, FR-09 | `JOIN` of three tables (`tickets` + `services` + `LEFT JOIN operators`) |
| What number am I in my service's line, out of how many? | Student waiting (Sammy Bautista) | FR-05, FR-06 | Window function (`ROW_NUMBER()` and `COUNT()` over `PARTITION BY service_id`) in a CTE |
| How many tickets joined, were served, no-showed, unreadable, or left each day (last 7 days), and what is the served rate? | Staff (Kuya Jun Ramos) | FR-16 | Aggregate with `COUNT(*) FILTER (WHERE ...)` in a CTE (`Asia/Manila` timezone) |
| Which services had tickets today—including services with zero tickets—and what is their average wait time? | Staff (Kuya Jun Ramos) | FR-09, FR-14, FR-16 | `LEFT JOIN` with `GROUP BY` (date condition in `ON`) and `AVG(called_at - created_at)` |
| Which active waiting tickets have waited longer than the historical average call wait? | Staff (Kuya Jun Ramos) | FR-08 | Scalar subquery (`AVG(called_at - created_at)`) inside the dashboard query |
| *(Kuya Jun's Persona Report)* How many students left or no-showed before being served, grouped by service and day? | Staff (Kuya Jun Ramos — Week 4 reflection) | FR-07, FR-11, FR-16 | `JOIN` + `GROUP BY` + `COUNT(*) FILTER` + `HAVING` / CTE |

---

## 1b. REST API Endpoints (`/api/v1`)

All API routes live under `/api/v1`, use plural resource nouns and `snake_case` JSON fields, encode actions via HTTP methods, and return a unified JSON error envelope (`{"title", "status", "errors"}`).

| Method and path | Purpose | Success | Errors | Requirement |
| :--- | :--- | :--- | :--- | :--- |
| `GET /api/v1/services` | List active print services | `200` | — | FR-14 |
| `GET /api/v1/tickets?status=waiting` | List tickets, filtered by `status` / `service_id` and paged (`limit`, `offset`) | `200` | `400` | FR-08, FR-09 |
| `POST /api/v1/tickets` | Join the print queue with document & print specifications | `201` (`Location`) | `400`, `422`, `409` | FR-01, FR-02, FR-03, FR-04 |
| `GET /api/v1/tickets/{id}` | Retrieve one ticket with its live window-function `position` and `in_line` | `200` | `404` | FR-05 |
| `PATCH /api/v1/tickets/{id}` | Transition ticket status (`waiting`, `called`, `served`, `no-show`, `unreadable`, `left`) and optional `operator_id` | `200` | `400`, `404`, `409`, `422` | FR-07, FR-10, FR-11, FR-12 |
| `DELETE /api/v1/tickets/{id}` | Permanently remove a mistaken ticket | `204` | `404` | FR-08 |
| `POST /api/v1/services/{id}/call-next` | Safely call the oldest waiting ticket for a service (`FOR UPDATE SKIP LOCKED`) | `200` | `400`, `404`, `409` | FR-10, NFR-02 |
| `GET /api/v1/operators` | *(sPrint resource)* List copy-shop operators (optional `?active=true\|false`) | `200` | `400` | FR-10 |
| `POST /api/v1/operators` | *(sPrint resource)* Register a new copy-shop operator | `201` (`Location`) | `400`, `422` | FR-10 |
| `PATCH /api/v1/operators/{id}` | *(sPrint resource)* Update operator name, role, or `is_active` duty status | `200` | `400`, `404`, `422` | FR-10 |
