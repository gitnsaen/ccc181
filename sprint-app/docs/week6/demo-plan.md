# sPrint Initial Demonstration Plan

**Presentation:** Initial Week 6 presentation, December 2, 2026  
**Target duration:** 7 minutes  
**Final demonstration:** December 16, 2026; reserve an additional 2–3 minutes for the Flutter app when it is implemented.

## Seven-Minute Run of Show

| Time | Part | What to show |
|---|---|---|
| 0:00–1:00 | Problem | Explain the campus copy-shop line, Sammy Bautista's need to leave the physical queue without losing her place, and Kuya Jun Ramos's need to process jobs and identify abandonment. State the MVP: students join and track a print queue while staff call and process tickets. |
| 1:00–3:00 | User flow | At phone width, submit a print ticket, show its ticket number and live position, then open Staff and call and serve a ticket. Mention service filtering, rush status, and unreadable-file handling. |
| 3:00–4:00 | Data | Show the ERD in `docs/week4/erd.png`, a row in PostgreSQL, and `/staff/reports`. Explain that tickets retain their service/operator relationships and that statuses support reporting. |
| 4:00–6:00 | API | Run the `sPrint REST API` Postman collection. Show one successful response and one expected failure such as invalid ticket `422` or invalid status transition `409`. Use `docs/api.md` to point out versioned resources and the shared JSON error shape. |
| 6:00–7:00 | Code | Walk through `queries.py` `call_next()`: FIFO ordering, `FOR UPDATE SKIP LOCKED`, status update, and short transaction commit. Connect the row lock to two operators clicking Call next concurrently. |

## Setup and Failure Plan

Before the presentation:

1. Start Docker and confirm `docker compose ps` reports PostgreSQL healthy.
2. Apply migrations and seed the four services.
3. Start Flask and check the home page, staff dashboard, reports page, and `/api/v1/services`.
4. Ensure the Postman collection variables use a valid active `service_id` and existing `operator_id`; the collection itself creates a ticket and exercises call-next.
5. Keep screenshots ready for the staff reports page and Postman Collection Runner in `docs/week6/screenshots/`.
6. If live network access fails, use local Docker and the saved screenshots; do not rely on an external API.

## Likely Questions and Prepared Answers

### Data

**Q: Why these tables and keys, and what happens on delete?**  
**A:** `tickets` records each print job and references `services` with a required foreign key. Its optional `operator_id` uses `ON DELETE SET NULL`, preserving ticket history if an operator is removed. Services use `ON DELETE RESTRICT` when tickets reference them, so staff deactivate a used service instead of breaking historical records. Ticket numbers use a PostgreSQL identity plus a unique constraint.

### Queries

**Q: Walk me through the staff queue join.**  
**A:** `WAITING_LIST` in `queries.py` selects active tickets and joins services for the service name and operators for the optional assigned operator. The operator join is left-sided because tickets can be unassigned. This loads the dashboard's queue information in one query instead of lazy-loading relationships per row.

**Q: Where is your index used?**  
**A:** `ix_tickets_waiting` indexes `(service_id, created_at)` only for `status = 'waiting'`. `docs/week6/performance.md` records PostgreSQL choosing its bitmap index scan for the service queue query after migration.

### Concurrency

**Q: What if two staff members click Call next at the same time?**  
**A:** `call_next()` uses `with_for_update(skip_locked=True)` while selecting the oldest waiting ticket. A concurrent transaction skips a ticket already locked by another operator; the update and commit happen in a short transaction.

### API Design

**Q: Why the status code, and why PATCH rather than PUT?**  
**A:** `POST` returns `201 Created` and a `Location` for a new ticket; malformed JSON is `400`, valid JSON with invalid fields is `422`, and a transition conflicting with ticket state is `409`. `PATCH` changes only status or operator assignment, rather than replacing every print-job field as `PUT` would.

### Validation

**Q: What stops bad data if someone skips the web form?**  
**A:** The API validates JSON types, required values, active service existence, student ID format, page count, and print options on the server. Database check, foreign-key, identity, and unique constraints provide a final integrity boundary.

### Process

**Q: Show the issue, branch, and pull request.**  
**A:** Show the Week 6 issue and `feature/week6-api` branch, then open the pull request once it is created. The PR link is intentionally not listed here until the PR exists.

## Rehearsal Checklist

- [ ] Rehearse once with a 7-minute timer.
- [ ] Confirm the demo data and browser tabs are ready.
- [ ] Capture fresh reports and API success/error screenshots in `docs/week6/screenshots/`.
