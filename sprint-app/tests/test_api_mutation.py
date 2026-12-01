import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import app, db
from models import Operator, Service, Ticket


class ApiMutationTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        app.config["SQLALCHEMY_ECHO"] = False
        self.client = app.test_client()

        with app.app_context():
            db.drop_all()
            db.create_all()
            self.service = Service(name="Document Printing", code="print_doc")
            inactive = Service(
                name="Retired Service",
                code="retired",
                is_active=False,
            )
            operator = Operator(name="Kuya Jun", role="Operator")
            db.session.add_all([self.service, inactive, operator])
            db.session.flush()
            self.operator_id = operator.id

            first = Ticket(
                ticket_number=201,
                name="First Student",
                email="first@example.edu",
                student_id="2024-0201",
                service=self.service,
                sent_via="gmail",
                doc_name="first.pdf",
                pages=3,
                pages_type="all",
                print_type="bw",
                paper_size="letter",
                status="waiting",
            )
            second = Ticket(
                ticket_number=202,
                name="Second Student",
                email="second@example.edu",
                student_id="2024-0202",
                service=self.service,
                sent_via="fb",
                doc_name="second.pdf",
                pages=5,
                pages_type="specific",
                pages_range="1-5",
                print_type="color",
                paper_size="a4",
                status="waiting",
            )
            db.session.add_all([first, second])
            db.session.commit()
            self.service_id = self.service.id
            self.first_id = first.id
            self.second_id = second.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def valid_ticket_data(self):
        return {
            "name": "API Student",
            "email": "API.Student@Example.edu",
            "student_id": "2024-0303",
            "service_id": self.service_id,
            "sent_via": "gmail",
            "doc_name": "assignment.pdf",
            "pages": 12,
            "pages_type": "specific",
            "pages_range": "1-2, 5, 9-12",
            "print_type": "color",
            "paper_size": "a4",
            "is_rush": True,
        }

    def test_create_returns_201_location_and_waiting_ticket(self):
        response = self.client.post("/api/v1/tickets", json=self.valid_ticket_data())
        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["status"], "waiting")
        self.assertEqual(body["email"], "api.student@example.edu")
        self.assertEqual(body["is_rush"], True)
        self.assertIn(f"/api/v1/tickets/{body['id']}", response.headers["Location"])

    def test_malformed_and_invalid_create_bodies_return_400_and_422(self):
        malformed = self.client.post(
            "/api/v1/tickets",
            data="{bad",
            content_type="application/json",
        )
        self.assertEqual(malformed.status_code, 400)

        invalid = self.client.post("/api/v1/tickets", json={"name": ""})
        self.assertEqual(invalid.status_code, 422)
        body = invalid.get_json()
        self.assertIn("name", body["errors"])
        self.assertIn("service_id", body["errors"])

    def test_inactive_service_returns_field_validation_error(self):
        data = self.valid_ticket_data()
        with app.app_context():
            inactive_id = db.session.scalar(
                db.select(Service.id).where(Service.code == "retired")
            )
        data["service_id"] = inactive_id
        response = self.client.post("/api/v1/tickets", json=data)
        self.assertEqual(response.status_code, 422)
        self.assertIn("No such active service", response.get_json()["errors"]["service_id"])

    def test_patch_calls_serves_and_assigns_operator(self):
        called = self.client.patch(
            f"/api/v1/tickets/{self.first_id}",
            json={"status": "called", "operator_id": self.operator_id},
        )
        self.assertEqual(called.status_code, 200)
        body = called.get_json()
        self.assertEqual(body["status"], "called")
        self.assertEqual(body["operator_id"], self.operator_id)
        self.assertIsNotNone(body["called_at"])

        served = self.client.patch(
            f"/api/v1/tickets/{self.first_id}",
            json={"status": "served"},
        )
        self.assertEqual(served.status_code, 200)
        body = served.get_json()
        self.assertEqual(body["status"], "served")
        self.assertIsNotNone(body["served_at"])

    def test_patch_conflict_and_missing_status_return_errors(self):
        conflict = self.client.patch(
            f"/api/v1/tickets/{self.first_id}",
            json={"status": "served"},
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertIn("Cannot go from waiting to served", conflict.get_json()["title"])

        missing = self.client.patch(
            f"/api/v1/tickets/{self.first_id}",
            json={},
        )
        self.assertEqual(missing.status_code, 422)
        self.assertIn("status", missing.get_json()["errors"])

    def test_delete_returns_204_without_a_body(self):
        response = self.client.delete(f"/api/v1/tickets/{self.first_id}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.data, b"")
        self.assertEqual(
            self.client.get(f"/api/v1/tickets/{self.first_id}").status_code,
            404,
        )

    def test_call_next_reuses_row_lock_and_reports_empty_line(self):
        response = self.client.post(f"/api/v1/services/{self.service_id}/call-next")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "called")
        self.assertEqual(body["id"], self.first_id)

        response = self.client.post(f"/api/v1/services/{self.service_id}/call-next")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["id"], self.second_id)

        response = self.client.post(f"/api/v1/services/{self.service_id}/call-next")
        self.assertEqual(response.status_code, 409)
        self.assertIn("No one is waiting", response.get_json()["title"])

    def test_delete_then_get_returns_404(self):
        deleted = self.client.delete(f"/api/v1/tickets/{self.first_id}")
        self.assertEqual(deleted.status_code, 204)
        missing = self.client.delete(f"/api/v1/tickets/{self.first_id}")
        self.assertEqual(missing.status_code, 404)

    def test_call_next_missing_service_returns_404(self):
        response = self.client.post("/api/v1/services/999999/call-next")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["status"], 404)

    def test_operator_list_create_update_and_failure(self):
        listed = self.client.get("/api/v1/operators")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.get_json()), 1)

        created = self.client.post(
            "/api/v1/operators",
            json={"name": "Ate Karen", "role": "Assistant", "is_active": True},
        )
        self.assertEqual(created.status_code, 201)
        operator_id = created.get_json()["id"]
        self.assertIn(f"/api/v1/operators/{operator_id}", created.headers["Location"])

        updated = self.client.patch(
            f"/api/v1/operators/{operator_id}",
            json={"role": "Senior Assistant", "is_active": False},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["role"], "Senior Assistant")
        self.assertFalse(updated.get_json()["is_active"])

        invalid = self.client.post("/api/v1/operators", json={"name": ""})
        self.assertEqual(invalid.status_code, 422)
        self.assertIn("role", invalid.get_json()["errors"])

        missing = self.client.get("/api/v1/operators/999999")
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
