"""REST API for sPrint."""

from flask import Blueprint, current_app, request
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, db
from queries import queue_position


api = Blueprint("api", __name__, url_prefix="/api/v1")

STATUSES = {"waiting", "called", "served", "no-show", "unreadable", "left"}


def problem(status, title, errors=None):
    """Return the single JSON error shape used by every API endpoint."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(error):
    return problem(error.code, error.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(error):
    if request.path.startswith(api.url_prefix):
        return problem(error.code, error.name)
    return error


@api.errorhandler(Exception)
def server_error(error):
    db.session.rollback()
    current_app.logger.exception(error)
    return problem(500, "Something went wrong.")


def service_json(service):
    return {
        "id": service.id,
        "name": service.name,
        "code": service.code,
        "is_active": service.is_active,
        "created_at": service.created_at.isoformat() if service.created_at else None,
    }


def ticket_json(ticket):
    position, in_line = queue_position(ticket.id)
    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "name": ticket.name,
        "email": ticket.email,
        "student_id": ticket.student_id,
        "service_id": ticket.service_id,
        "service": ticket.service.name,
        "operator_id": ticket.operator_id,
        "sent_via": ticket.sent_via,
        "doc_name": ticket.doc_name,
        "pages": ticket.pages,
        "pages_type": ticket.pages_type,
        "pages_range": ticket.pages_range,
        "print_type": ticket.print_type,
        "paper_size": ticket.paper_size,
        "is_rush": ticket.is_rush,
        "status": ticket.status,
        "position": position,
        "in_line": in_line,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "called_at": ticket.called_at.isoformat() if ticket.called_at else None,
        "served_at": ticket.served_at.isoformat() if ticket.served_at else None,
    }


@api.get("/services")
def list_services():
    stmt = (
        db.select(Service)
        .where(Service.is_active.is_(True))
        .order_by(Service.name, Service.id)
    )
    return [service_json(service) for service in db.session.scalars(stmt).all()]


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")

    limit_value = request.args.get("limit")
    offset_value = request.args.get("offset")
    if limit_value is not None and not limit_value.isdigit():
        return problem(400, "Limit must be a positive integer.")
    if offset_value is not None and not offset_value.isdigit():
        return problem(400, "Offset must be a non-negative integer.")

    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    if limit_value is not None and int(limit_value) < 1:
        return problem(400, "Limit must be a positive integer.")

    base = db.select(Ticket).where(Ticket.status == status)

    service_id_value = request.args.get("service_id")
    if service_id_value is not None:
        if not service_id_value.isdigit():
            return problem(400, "service_id must be a positive integer.")
        base = base.where(Ticket.service_id == int(service_id_value))

    total = db.session.scalar(
        db.select(func.count()).select_from(base.subquery())
    )
    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [ticket_json(ticket) for ticket in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)
    return ticket_json(ticket)
