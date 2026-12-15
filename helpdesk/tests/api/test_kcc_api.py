from types import SimpleNamespace

from frappe.tests.utils import FrappeTestCase

from helpdesk.api.kcc import _can_access


class TestKCCTicketScope(FrappeTestCase):
    def test_global_roles_can_access_citywide_tickets(self):
        ticket = SimpleNamespace(kcc_ward_id=7, kcc_department="Engineering", kcc_assigned_staff="staff@example.com")
        for role in ("mayor", "ceo", "secretary"):
            with self.subTest(role=role):
                self.assertTrue(_can_access(ticket, {"role": role, "user": "x", "department": None, "ward_id": None}))

    def test_ward_roles_are_limited_to_their_ward(self):
        ticket = SimpleNamespace(kcc_ward_id=7, kcc_department="Engineering", kcc_assigned_staff="staff@example.com")
        actor = {"role": "ward_councillor", "user": "ward7@example.com", "department": None, "ward_id": 7}
        self.assertTrue(_can_access(ticket, actor))
        actor["ward_id"] = 8
        self.assertFalse(_can_access(ticket, actor))

    def test_department_head_is_limited_to_department(self):
        ticket = SimpleNamespace(kcc_ward_id=7, kcc_department="Engineering", kcc_assigned_staff="staff@example.com")
        actor = {"role": "department_head", "user": "head@example.com", "department": "Engineering", "ward_id": None}
        self.assertTrue(_can_access(ticket, actor))
        actor["department"] = "Health"
        self.assertFalse(_can_access(ticket, actor))

    def test_department_staff_sees_only_assigned_tickets(self):
        ticket = SimpleNamespace(kcc_ward_id=7, kcc_department="Engineering", kcc_assigned_staff="staff@example.com")
        actor = {"role": "department_staff", "user": "staff@example.com", "department": "Engineering", "ward_id": None}
        self.assertTrue(_can_access(ticket, actor))
        actor["user"] = "other@example.com"
        self.assertFalse(_can_access(ticket, actor))
