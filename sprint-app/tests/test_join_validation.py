import os
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import app, db
from models import Service, Ticket


class JoinStudentIdValidationTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        self.client = app.test_client()

        with app.app_context():
            db.drop_all()
            db.create_all()
            service = Service(name="Test printing", code="test_print")
            db.session.add(service)
            db.session.commit()
            self.service_id = service.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def post_join(self, student_id):
        return self.client.post(
            "/join",
            data={
                "name": "Test Student",
                "email": "student@example.edu",
                "student_id": student_id,
                "service_id": str(self.service_id),
                "sent_via": "gmail",
                "doc_name": "test.pdf",
                "pages_type": "all",
                "pages_count": "1",
                "print_type": "bw",
                "paper_size": "letter",
            },
        )

    def test_join_form_declares_student_id_format(self):
        response = self.client.get("/join")

        self.assertIn(b'minlength="9" maxlength="9"', response.data)
        self.assertIn(b'pattern="[0-9]{4}-[0-9]{4}"', response.data)

    def test_does_not_flag_valid_student_id(self):
        response = self.client.post("/join", data={"student_id": "2024-0820"})

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(b'id="student_id-error"', response.data)

    def test_rejects_student_ids_not_in_required_format(self):
        invalid_ids = (
            "",
            "123-4567",
            "12345-6789",
            "1234-567",
            "1234-56789",
            "abcd-1234",
            "1234 5678",
        )
        for student_id in invalid_ids:
            with self.subTest(student_id=student_id):
                response = self.post_join(student_id)

                self.assertEqual(response.status_code, 400)
                self.assertIn(b"Enter your student ID in ####-#### format", response.data)
                with app.app_context():
                    self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(Ticket)), 0)


if __name__ == "__main__":
    unittest.main()
