"""Install KCC-specific metadata without changing upstream Helpdesk DocTypes."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def after_migrate() -> None:
    """Create KCC ticket and staff-scope fields idempotently."""
    custom_fields = {
        "User": [
            {
                "fieldname": "kcc_section",
                "label": "KCC Access Scope",
                "fieldtype": "Section Break",
                "insert_after": "language",
            },
            {
                "fieldname": "kcc_role",
                "label": "KCC Role",
                "fieldtype": "Select",
                "options": "\nmayor\nceo\nsecretary\ndepartment_head\ndepartment_staff\nward_councillor\nward_office_staff",
                "insert_after": "kcc_section",
            },
            {
                "fieldname": "kcc_department",
                "label": "KCC Department",
                "fieldtype": "Data",
                "insert_after": "kcc_role",
            },
            {
                "fieldname": "kcc_ward_id",
                "label": "KCC Ward ID",
                "fieldtype": "Int",
                "insert_after": "kcc_department",
            },
            {
                "fieldname": "kcc_active",
                "label": "KCC Account Active",
                "fieldtype": "Check",
                "default": "0",
                "insert_after": "kcc_ward_id",
            },
        ],
        "HD Ticket": [
            {
                "fieldname": "kcc_section",
                "label": "KCC Municipal Ticket",
                "fieldtype": "Section Break",
                "insert_after": "subject",
                "collapsible": 1,
            },
            {
                "fieldname": "kcc_reference",
                "label": "KCC Reference",
                "fieldtype": "Data",
                "insert_after": "kcc_section",
                "unique": 1,
                "in_list_view": 1,
                "read_only": 1,
            },
            {
                "fieldname": "kcc_legacy_complaint_id",
                "label": "Legacy Complaint ID",
                "fieldtype": "Data",
                "insert_after": "kcc_reference",
                "read_only": 1,
            },
            {
                "fieldname": "kcc_ward_id",
                "label": "Ward",
                "fieldtype": "Int",
                "insert_after": "kcc_legacy_complaint_id",
                "in_list_view": 1,
            },
            {
                "fieldname": "kcc_department",
                "label": "KCC Department",
                "fieldtype": "Data",
                "insert_after": "kcc_ward_id",
                "in_list_view": 1,
            },
            {
                "fieldname": "kcc_workflow_state",
                "label": "KCC Workflow State",
                "fieldtype": "Select",
                "options": "received\nrouting_requested\nassigned_to_department\nassigned_to_staff\nin_progress\nawaiting_ceo_approval\nrework\napproved",
                "default": "received",
                "insert_after": "kcc_department",
                "in_list_view": 1,
            },
            {
                "fieldname": "kcc_source",
                "label": "KCC Source",
                "fieldtype": "Select",
                "options": "\nCitizen App\nCall Centre\nWard Office\nAdmin\nLegacy Complaint",
                "insert_after": "kcc_workflow_state",
            },
            {
                "fieldname": "kcc_citizen_phone",
                "label": "Citizen Phone",
                "fieldtype": "Data",
                "insert_after": "kcc_source",
            },
            {
                "fieldname": "kcc_assigned_staff",
                "label": "KCC Assigned Staff",
                "fieldtype": "Link",
                "options": "User",
                "insert_after": "kcc_citizen_phone",
                "in_list_view": 1,
            },
            {
                "fieldname": "kcc_completion_note",
                "label": "Completion Note",
                "fieldtype": "Small Text",
                "insert_after": "kcc_assigned_staff",
            },
            {
                "fieldname": "kcc_approved_by",
                "label": "Approved By (CEO)",
                "fieldtype": "Link",
                "options": "User",
                "insert_after": "kcc_completion_note",
                "read_only": 1,
            },
            {
                "fieldname": "kcc_approved_at",
                "label": "CEO Approval Time",
                "fieldtype": "Datetime",
                "insert_after": "kcc_approved_by",
                "read_only": 1,
            },
        ],
    }
    create_custom_fields(custom_fields, update=True)
    frappe.clear_cache(doctype="User")
    frappe.clear_cache(doctype="HD Ticket")
