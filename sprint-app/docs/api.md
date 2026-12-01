# sPrint REST API Reference

Base URL: `http://127.0.0.1:5000`

All endpoints are under `/api/v1`. JSON keys use `snake_case`. Successful bodies use resource JSON. Errors use:

```json
{"title": "Not Found", "status": 404, "errors": {"field": "Optional field-level message"}}
```

`errors` is omitted when it does not apply.

## Endpoint Summary

| Method | Path | Purpose | Success | Main errors |
|---|---|---|---:|---|
| GET | `/api/v1/services` | List active services | 200 | — |
| GET | `/api/v1/tickets` | Filter and page tickets | 200 | 400 |
| POST | `/api/v1/tickets` | Create a waiting ticket | 201 | 400, 422, 409 |
| GET | `/api/v1/tickets/{ticket_id}` | Read one ticket and queue position | 200 | 404 |
| PATCH | `/api/v1/tickets/{ticket_id}` | Change status or assigned operator | 200 | 400, 404, 409, 422 |
| DELETE | `/api/v1/tickets/{ticket_id}` | Permanently delete a ticket | 204 | 404, 409 |
| POST | `/api/v1/services/{service_id}/call-next` | Call the oldest waiting ticket | 200 | 404, 409 |
| GET | `/api/v1/operators` | List operators, optionally by active state | 200 | 400 |
| POST | `/api/v1/operators` | Create an operator | 201 | 400, 422, 409 |
| GET | `/api/v1/operators/{operator_id}` | Read one operator | 200 | 404 |
| PATCH | `/api/v1/operators/{operator_id}` | Change operator fields | 200 | 400, 404, 422, 409 |

## GET /api/v1/services

List active print services. No parameters.

**200 OK**

```json
[{"id": 1, "name": "Document Printing (B&W / Color)", "code": "print_doc", "is_active": true, "created_at": "2026-12-01T12:22:50.787757+00:00"}]
```

**404 HTML on `/does-not-exist`; API routing failures remain JSON**

```json
{"title": "Not Found", "status": 404}
```

## GET /api/v1/tickets

Query parameters: `status` (default `waiting`; allowed statuses include `waiting`, `called`, `served`, `no-show`, `unreadable`, and `left`), `service_id`, `limit` (1–100, default 20), and `offset`.

**200 OK**

```json
{"items": [{"id": 6, "ticket_number": 6, "status": "waiting", "service_id": 1, "service": "Document Printing (B&W / Color)", "position": 1, "in_line": 1, "created_at": "2026-12-01T12:46:12.148189+00:00", "called_at": null}], "total": 1, "limit": 20, "offset": 0}
```

**400 Bad Request**

```json
{"title": "Unknown status 'cancelled'.", "status": 400}
```

## POST /api/v1/tickets

Join the print queue.

**Body**

```json
{"name": "Live Student", "email": "live@example.edu", "student_id": "2024-0001", "service_id": 1, "sent_via": "gmail", "doc_name": "live.pdf", "pages": 2, "pages_type": "all", "print_type": "bw", "paper_size": "letter", "is_rush": false}
```

**201 Created** · `Location: /api/v1/tickets/6`

```json
{"id": 6, "ticket_number": 6, "name": "Live Student", "email": "live@example.edu", "student_id": "2024-0001", "service_id": 1, "service": "Document Printing (B&W / Color)", "operator_id": null, "status": "waiting", "position": 1, "in_line": 1, "created_at": "2026-12-01T12:46:12.148189+00:00", "called_at": null}
```

**422 Unprocessable**

```json
{"title": "Invalid ticket.", "status": 422, "errors": {"email": "Enter a valid email address.", "service_id": "No such active service."}}
```

**400 malformed JSON**

```json
{"title": "Body must be a JSON object.", "status": 400}
```

## GET /api/v1/tickets/{ticket_id}

**Success — 200 OK**

```json
{"id": 6, "ticket_number": 6, "status": "waiting", "service_id": 1, "service": "Document Printing (B&W / Color)", "position": 1, "in_line": 1, "created_at": "2026-12-01T12:46:12.148189+00:00", "called_at": null}
```

**404 Not Found**

```json
{"title": "Not Found", "status": 404}
```

## PATCH /api/v1/tickets/{ticket_id}

The body may contain `status`, `operator_id`, or both. Allowed waiting status transitions are `called`, `no-show`, `unreadable`, or `left`. Called tickets may become `served`, `no-show`, `unreadable`, `left`, or return to `waiting`.

**200 OK**

```json
{"id": 6, "status": "called", "operator_id": 1, "called_at": "2026-12-01T12:46:45.503840+00:00", "served_at": null}
```

**409 Conflict**

```json
{"title": "Cannot go from waiting to served.", "status": 409}
```

**422 Unprocessable**

```json
{"title": "Invalid change.", "status": 422, "errors": {"status": "Required unless operator_id is provided."}}
```

## DELETE /api/v1/tickets/{ticket_id}

**204 No Content** — empty response body.

**404 Not Found**

```json
{"title": "Not Found", "status": 404}
```

## POST /api/v1/services/{service_id}/call-next

Calls the oldest waiting ticket for the service through `FOR UPDATE SKIP LOCKED`.

**200 OK**

```json
{"id": 6, "ticket_number": 6, "status": "called", "service_id": 1, "called_at": "2026-12-01T12:46:45.503840+00:00"}
```

**409 Conflict**

```json
{"title": "No one is waiting for this service.", "status": 409}
```

## GET /api/v1/operators

Optional query parameter: `active=true` or `active=false`.

**200 OK**

```json
[{"id": 1, "name": "Kuya Jun", "role": "Operator", "is_active": true, "created_at": "2026-12-01T12:22:50.787757+00:00"}]
```

**400 Bad Request**

```json
{"title": "active must be 'true' or 'false'.", "status": 400}
```

## POST /api/v1/operators

**Body**

```json
{"name": "Ate Karen", "role": "Assistant", "is_active": true}
```

**201 Created** · `Location: /api/v1/operators/2`

```json
{"id": 2, "name": "Ate Karen", "role": "Assistant", "is_active": true, "created_at": "2026-12-01T12:22:50.787757+00:00"}
```

**422 Unprocessable**

```json
{"title": "Invalid operator.", "status": 422, "errors": {"name": "Required, up to 100 characters.", "role": "Required, up to 50 characters."}}
```

## GET /api/v1/operators/{operator_id}

**200 OK**

```json
{"id": 1, "name": "Kuya Jun", "role": "Operator", "is_active": true}
```

**404 Not Found**

```json
{"title": "Not Found", "status": 404}
```

## PATCH /api/v1/operators/{operator_id}

Optional fields: `name`, `role`, `is_active`.

**200 OK**

```json
{"id": 2, "name": "Ate Karen", "role": "Senior Assistant", "is_active": false}
```

**422 Unprocessable**

```json
{"title": "Invalid change.", "status": 422, "errors": {"role": "Required, up to 50 characters."}}
```
