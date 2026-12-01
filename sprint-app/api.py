"""REST API for sPrint."""

import re

from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from models import Operator, Service, Ticket, db
from queries import call_next, queue_position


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


def operator_json(operator):
    return {
        "id": operator.id,
        "name": operator.name,
        "role": operator.role,
        "is_active": operator.is_active,
        "created_at": operator.created_at.isoformat() if operator.created_at else None,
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


def validate_ticket(data):
    errors = {}

    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        errors["name"] = "Required, up to 100 characters."

    email = data.get("email")
    if not isinstance(email, str) or "@" not in email.strip() or len(email.strip()) > 255:
        errors["email"] = "Enter a valid email address."

    student_id = data.get("student_id")
    if not isinstance(student_id, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{4}", student_id.strip()):
        errors["student_id"] = "Enter ####-#### format (for example, 2024-0820)."

    service_id = data.get("service_id")
    if not isinstance(service_id, int) or isinstance(service_id, bool):
        errors["service_id"] = "Required integer."
    else:
        service = db.session.get(Service, service_id)
        if service is None or not service.is_active:
            errors["service_id"] = "No such active service."

    sent_via = data.get("sent_via")
    if sent_via not in ("gmail", "fb"):
        errors["sent_via"] = "Must be 'gmail' or 'fb'."

    doc_name = data.get("doc_name")
    if not isinstance(doc_name, str) or not doc_name.strip():
        errors["doc_name"] = "Required."

    pages = data.get("pages")
    if not isinstance(pages, int) or isinstance(pages, bool) or pages <= 0:
        errors["pages"] = "Must be an integer greater than 0."

    pages_type = data.get("pages_type")
    if pages_type not in ("all", "specific"):
        errors["pages_type"] = "Must be 'all' or 'specific'."
    elif pages_type == "specific":
        pages_range = data.get("pages_range")
        if not isinstance(pages_range, str) or not pages_range.strip():
            errors["pages_range"] = "Required when pages_type is 'specific'."

    print_type = data.get("print_type")
    if print_type not in ("bw", "color"):
        errors["print_type"] = "Must be 'bw' or 'color'."

    paper_size = data.get("paper_size")
    if paper_size not in ("letter", "a4", "legal"):
        errors["paper_size"] = "Must be 'letter', 'a4', or 'legal'."

    is_rush = data.get("is_rush", False)
    if not isinstance(is_rush, bool):
        errors["is_rush"] = "Must be true or false."

    return errors


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")

    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)

    ticket_values = dict(
        name=data["name"].strip(),
        email=data["email"].strip().lower(),
        student_id=data["student_id"].strip(),
        service_id=data["service_id"],
        sent_via=data["sent_via"],
        doc_name=data["doc_name"].strip(),
        pages=data["pages"],
        pages_type=data["pages_type"],
        pages_range=data["pages_range"].strip() if data["pages_type"] == "specific" else None,
        print_type=data["print_type"],
        paper_size=data["paper_size"],
        is_rush=data["is_rush"] if "is_rush" in data else False,
        status="waiting",
    )
    if db.engine.dialect.name == "sqlite":
        highest = db.session.scalar(
            db.select(func.max(Ticket.ticket_number))
        )
        ticket_values["ticket_number"] = (highest or 0) + 1

    ticket = Ticket(**ticket_values)
    db.session.add(ticket)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "The ticket conflicts with existing database constraints.")
    return ticket_json(ticket), 201, {
        "Location": url_for("api.get_ticket", ticket_id=ticket.id)
    }


NEXT = {
    "waiting": {"called", "no-show", "unreadable", "left"},
    "called": {"served", "no-show", "unreadable", "left", "waiting"},
}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")

    if "status" not in data and "operator_id" not in data:
        return problem(422, "Invalid change.", {
            "status": "Required unless operator_id is provided."
        })

    new_status = data.get("status")
    if "status" in data:
        if new_status not in STATUSES:
            return problem(422, "Invalid change.", {
                "status": f"Must be one of {sorted(STATUSES)}."
            })
        if new_status not in NEXT.get(ticket.status, set()):
            return problem(
                409,
                f"Cannot go from {ticket.status} to {new_status}.",
            )

    if "operator_id" in data:
        operator_id = data["operator_id"]
        if operator_id is not None:
            if (
                not isinstance(operator_id, int)
                or isinstance(operator_id, bool)
            ):
                return problem(422, "Invalid change.", {
                    "operator_id": "Must be an integer or null."
                })
            if db.session.get(Operator, operator_id) is None:
                return problem(422, "Invalid change.", {
                    "operator_id": "No such operator."
                })
        ticket.operator_id = operator_id

    if "status" in data:
        old_status = ticket.status
        ticket.status = new_status
        if new_status == "called":
            ticket.called_at = func.now()
        elif new_status == "served":
            ticket.served_at = func.now()
        elif new_status == "waiting" and old_status == "called":
            ticket.called_at = None

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "The status or operator change conflicts with database constraints.")
    return ticket_json(ticket)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    ticket = db.get_or_404(Ticket, ticket_id)
    db.session.delete(ticket)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "The ticket cannot be deleted while referenced.")
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        return problem(404, "Not Found")
    ticket = call_next(service_id)
    if ticket is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(ticket)


@api.get("/operators")
def list_operators():
    stmt = db.select(Operator).order_by(Operator.name, Operator.id)
    active = request.args.get("active")
    if active is not None:
        if active not in ("true", "false"):
            return problem(400, "active must be 'true' or 'false'.")
        stmt = stmt.where(Operator.is_active.is_(active == "true"))
    return [operator_json(operator) for operator in db.session.scalars(stmt).all()]


@api.post("/operators")
def create_operator():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")

    errors = {}
    name = data.get("name")
    role = data.get("role")
    is_active = data.get("is_active", True)

    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        errors["name"] = "Required, up to 100 characters."
    if not isinstance(role, str) or not role.strip() or len(role.strip()) > 50:
        errors["role"] = "Required, up to 50 characters."
    if not isinstance(is_active, bool):
        errors["is_active"] = "Must be true or false."

    if errors:
        return problem(422, "Invalid operator.", errors)

    operator = Operator(
        name=name.strip(),
        role=role.strip(),
        is_active=is_active,
    )
    db.session.add(operator)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "The operator conflicts with existing constraints.")
    return operator_json(operator), 201, {
        "Location": url_for("api.get_operator", operator_id=operator.id)
    }


@api.get("/operators/<int:operator_id>")
def get_operator(operator_id):
    operator = db.get_or_404(Operator, operator_id)
    return operator_json(operator)


@api.patch("/operators/<int:operator_id>")
def update_operator(operator_id):
    operator = db.get_or_404(Operator, operator_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")

    allowed = {"name", "role", "is_active"}
    unknown = sorted(set(data) - allowed)
    if unknown:
        return problem(422, "Invalid change.", {
            field: "Unknown field." for field in unknown
        })

    errors = {}
    if "name" in data:
        name = data["name"]
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            errors["name"] = "Required, up to 100 characters."
        else:
            operator.name = name.strip()
    if "role" in data:
        role = data["role"]
        if not isinstance(role, str) or not role.strip() or len(role.strip()) > 50:
            errors["role"] = "Required, up to 50 characters."
        else:
            operator.role = role.strip()
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            errors["is_active"] = "Must be true or false."
        else:
            operator.is_active = data["is_active"]

    if errors:
        db.session.rollback()
        return problem(422, "Invalid change.", errors)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "The operator update conflicts with existing constraints.")
    return operator_json(operator)
