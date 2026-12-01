import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import app, db
from models import Service, Ticket


class ApiReadTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        self.client = app.test_client()

        with app.app_context():
            db.drop_all()
            db.create_all()
            active = Service(name="Document Printing", code="print_doc", is_active=True)
            inactive = Service(name="Retired Service", code="retired", is_active=False)
            db.session.add_all([active, inactive])
            db.session.flush()

            waiting = Ticket(
                ticket_number=101,
                name="First Student",
                email="first@example.edu",
                student_id="2024-0001",
                service=active,
                sent_via="gmail",
                doc_name="first.pdf",
                pages=3,
                pages_type="all",
                print_type="bw",
                paper_size="letter",
                status="waiting",
            )
            second = Ticket(
                ticket_number=102,
                name="Second Student",
                email="second@example.edu",
                student_id="2024-0002",
                service=active,
                sent_via="fb",
                doc_name="second.pdf",
                pages=5,
                pages_type="specific",
                pages_range="1-5",
                print_type="color",
                paper_size="a4",
                status="waiting",
            )
            db.session.add_all([waiting, second])
            db.session.commit()

            self.active_id = active.id
            self.waiting_id = waiting.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_list_services_returns_active_services_only(self):
        response = self.client.get("/api/v1/services")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "application/json")
        body = response.get_json()
        self.assertEqual([item["name"] for item in body], ["Document Printing"])
        self.assertTrue(body[0]["is_active"])

    def test_list_tickets_filters_pages_and_returns_stable_total(self):
        response = self.client.get(
            "/api/v1/tickets",
            query_string={"status": "waiting", "limit": 1, "offset": 0},
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["limit"], 1)
        self.assertEqual(body["offset"], 0)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["ticket_number"], 101)

    def test_get_ticket_returns_position_and_in_line(self):
        response = self.client.get(f"/api/v1/tickets/{self.waiting_id}")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["id"], self.waiting_id)
        self.assertEqual(body["service_id"], self.active_id)
        self.assertEqual(body["position"], 1)
        self.assertEqual(body["in_line"], 2)

    def test_missing_ticket_returns_standard_json_error(self):
        response = self.client.get("/api/v1/tickets/999999")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.get_json(),
            {"title": "Not Found", "status": 404},
        )

    def test_unknown_status_returns_json_400(self):
        response = self.client.get("/api/v1/tickets?status=nope")
        self.assertEqual(response.status_code, 400)
        body = response.get_json()
        self.assertEqual(body["status"], 400)
        self.assertIn("Unknown status", body["title"])

    def test_wrong_api_url_and_method_return_json_errors(self):
        missing = self.client.get("/api/v1/not-a-resource")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.get_json()["status"], 404)

        wrong_method = self.client.post("/api/v1/services")
        self.assertEqual(wrong_method.status_code, 405)
        self.assertEqual(wrong_method.get_json()["status"], 405)

    def test_html_route_keeps_normal_html_404(self):
        response = self.client.get("/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(response.content_type.startswith("text/html"))


if __name__ == "__main__":
    unittest.main()
