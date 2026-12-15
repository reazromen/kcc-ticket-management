"""KCC ticket API.

Citizen submissions are accepted only from the trusted KCC backend using a
site-configured shared token. Staff actions use Frappe sessions and KCC scope
fields; no client-supplied role or ward is trusted.
"""

from __future__ import annotations

import hmac
from typing import Any

import frappe
from frappe import _
from frappe.utils import now_datetime

GLOBAL_ROLES = {"mayor", "ceo", "secretary"}
WARD_ROLES = {"ward_councillor", "ward_office_staff"}
DEPARTMENT_ROLES = {"department_head", "department_staff"}


def _payload() -> dict[str, Any]:
    data = frappe.request.get_json(silent=True) if getattr(frappe, "request", None) else None
    return data if isinstance(data, dict) else dict(frappe.local.form_dict)


def _trusted_kcc_request() -> None:
    expected = frappe.conf.get("kcc_integration_token")
    supplied = frappe.request.headers.get("X-KCC-Token") if getattr(frappe, "request", None) else None
    if not expected or not supplied or not hmac.compare_digest(str(expected), str(supplied)):
        frappe.throw(_("KCC integration authentication failed"), frappe.PermissionError)


def _staff() -> dict[str, Any]:
    user = frappe.session.user
    if not user or user == "Guest":
        frappe.throw(_("Please sign in"), frappe.PermissionError)
    row = frappe.db.get_value(
        "User", user,
        ["kcc_role", "kcc_department", "kcc_ward_id", "kcc_active"],
        as_dict=True,
    )
    if not row or not row.kcc_active or not row.kcc_role:
        frappe.throw(_("This account has no active KCC assignment"), frappe.PermissionError)
    role = row.kcc_role
    if role not in GLOBAL_ROLES | WARD_ROLES | DEPARTMENT_ROLES:
        frappe.throw(_("Invalid KCC role"), frappe.PermissionError)
    if role in WARD_ROLES and not (1 <= int(row.kcc_ward_id or 0) <= 31):
        frappe.throw(_("A valid ward scope is required"), frappe.PermissionError)
    if role in DEPARTMENT_ROLES and not row.kcc_department:
        frappe.throw(_("A department scope is required"), frappe.PermissionError)
    return {"user": user, "role": role, "department": row.kcc_department, "ward_id": row.kcc_ward_id}


def _can_access(ticket: Any, actor: dict[str, Any]) -> bool:
    role = actor["role"]
    if role in GLOBAL_ROLES:
        return True
    if role in WARD_ROLES:
        return int(ticket.kcc_ward_id or 0) == int(actor["ward_id"] or 0)
    if role == "department_head":
        return ticket.kcc_department == actor["department"]
    if role == "department_staff":
        return ticket.kcc_department == actor["department"] and ticket.kcc_assigned_staff == actor["user"]
    return False


def _audit(ticket: Any, actor: dict[str, Any], action: str, note: str = "") -> None:
    detail = f"KCC workflow: {action}; actor={actor['user']}; role={actor['role']}"
    if note:
        detail += f"; note={note[:1000]}"
    ticket.add_comment("Info", detail)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def create_from_kcc() -> dict[str, Any]:
    """Idempotently import a citizen complaint from the KCC backend."""
    _trusted_kcc_request()
    data = _payload()
    legacy_id = str(data.get("complaint_id", "")).strip()
    subject = str(data.get("subject") or data.get("category") or "নাগরিক অভিযোগ").strip()[:180]
    description = str(data.get("description", "")).strip()
    ward_id = int(data.get("ward_id") or 0)
    if not legacy_id or not description:
        frappe.throw(_("complaint_id and description are required"))
    if ward_id and not 1 <= ward_id <= 31:
        frappe.throw(_("Ward must be between 1 and 31"))
    existing = frappe.db.get_value("HD Ticket", {"kcc_legacy_complaint_id": legacy_id}, "name")
    if existing:
        return {"ok": True, "duplicate": True, "ticket": existing}

    ticket = frappe.get_doc({
        "doctype": "HD Ticket",
        "subject": subject,
        "description": description,
        "kcc_reference": f"KCC-{legacy_id}"[:140],
        "kcc_legacy_complaint_id": legacy_id[:140],
        "kcc_ward_id": ward_id or None,
        "kcc_department": str(data.get("department", "")).strip()[:140] or None,
        "kcc_workflow_state": "received",
        "kcc_source": str(data.get("source", "Citizen App"))[:40],
        "kcc_citizen_phone": str(data.get("phone", ""))[:40],
        "via_customer_portal": 0,
    })
    ticket.insert(ignore_permissions=True)
    return {"ok": True, "duplicate": False, "ticket": ticket.name, "reference": ticket.kcc_reference}


@frappe.whitelist()
def list_tickets(limit: int = 100) -> dict[str, Any]:
    actor = _staff()
    limit = max(1, min(int(limit), 500))
    filters: dict[str, Any] = {}
    if actor["role"] in WARD_ROLES:
        filters["kcc_ward_id"] = actor["ward_id"]
    elif actor["role"] == "department_head":
        filters["kcc_department"] = actor["department"]
    elif actor["role"] == "department_staff":
        filters["kcc_assigned_staff"] = actor["user"]
    rows = frappe.get_all(
        "HD Ticket", filters=filters,
        fields=["name", "subject", "status", "priority", "kcc_reference", "kcc_ward_id", "kcc_department", "kcc_workflow_state", "kcc_source", "kcc_assigned_staff", "creation", "modified"],
        order_by="modified desc", limit_page_length=limit,
    )
    return {"items": rows, "count": len(rows), "scope": {k: actor[k] for k in ("role", "department", "ward_id")}}


@frappe.whitelist(methods=["POST"])
def transition(ticket_name: str, action: str, note: str = "", department: str = "", assigned_user: str = "") -> dict[str, Any]:
    actor = _staff()
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if not _can_access(ticket, actor):
        frappe.throw(_("You cannot access this ticket"), frappe.PermissionError)
    role = actor["role"]
    state = ticket.kcc_workflow_state or "received"
    note = str(note or "").strip()[:2000]

    if action == "route_request":
        if role not in WARD_ROLES:
            frappe.throw(_("Only ward offices can request routing"), frappe.PermissionError)
        state = "routing_requested"
    elif action == "assign_department":
        if role not in {"ceo", "secretary"}:
            frappe.throw(_("Only CEO or Secretary can assign departments"), frappe.PermissionError)
        department = str(department or "").strip()
        if not department or len(department) > 140:
            frappe.throw(_("A valid department is required"))
        ticket.kcc_department = department
        state = "assigned_to_department"
    elif action == "assign_staff":
        if role != "department_head" or ticket.kcc_department != actor["department"]:
            frappe.throw(_("Only the department head can assign staff in their department"), frappe.PermissionError)
        target = frappe.db.get_value("User", assigned_user, ["kcc_role", "kcc_department", "kcc_active"], as_dict=True)
        if not target or target.kcc_role != "department_staff" or target.kcc_department != actor["department"] or not target.kcc_active:
            frappe.throw(_("Selected staff member is not active in this department"))
        ticket.kcc_assigned_staff = assigned_user
        state = "assigned_to_staff"
    elif action == "start":
        if role != "department_staff" or ticket.kcc_assigned_staff != actor["user"]:
            frappe.throw(_("Only the assigned staff member can start work"), frappe.PermissionError)
        if state not in {"assigned_to_staff", "rework"}:
            frappe.throw(_("This ticket is not ready to start"))
        state = "in_progress"
    elif action == "submit":
        if role != "department_staff" or ticket.kcc_assigned_staff != actor["user"]:
            frappe.throw(_("Only the assigned staff member can submit completion"), frappe.PermissionError)
        if state != "in_progress":
            frappe.throw(_("Start the work before submitting completion"))
        if not note:
            frappe.throw(_("A completion note is required"))
        ticket.kcc_completion_note = note
        state = "awaiting_ceo_approval"
    elif action == "approve":
        if role != "ceo" or state != "awaiting_ceo_approval":
            frappe.throw(_("Only the CEO can approve submitted work"), frappe.PermissionError)
        ticket.kcc_approved_by = actor["user"]
        ticket.kcc_approved_at = now_datetime()
        state = "approved"
    elif action == "rework":
        if role != "ceo" or state != "awaiting_ceo_approval":
            frappe.throw(_("Only the CEO can return submitted work for rework"), frappe.PermissionError)
        if not note:
            frappe.throw(_("A rework note is required"))
        ticket.kcc_completion_note = note
        ticket.kcc_approved_by = None
        ticket.kcc_approved_at = None
        state = "rework"
    elif action == "note":
        if not note:
            frappe.throw(_("A note is required"))
    else:
        frappe.throw(_("Unsupported workflow action"))

    ticket.kcc_workflow_state = state
    ticket.save(ignore_permissions=True)
    _audit(ticket, actor, action, note)
    return {"ok": True, "ticket": ticket.name, "workflow_state": state}
