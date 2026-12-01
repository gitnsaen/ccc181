import os
import re
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import app, db
from models import Service


class ServicesActionsTests(unittest.TestCase):
    """FR-14: every service row shows Edit and Delete up front; the edit form
    is revealed by Edit and still submits to the same routes."""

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

    def test_each_row_has_edit_and_delete_buttons(self):
        html = self.client.get("/staff/services").get_data(as_text=True)

        self.assertIn('aria-label="Edit service Test printing"', html)
        self.assertIn('aria-label="Delete service Test printing"', html)
        self.assertIn(f'data-bs-target="#service-edit-{self.service_id}"', html)
        self.assertIn(f'action="/staff/services/{self.service_id}/edit"', html)
        self.assertIn(f'action="/staff/services/{self.service_id}/delete"', html)

    def test_edit_form_lives_inside_the_collapsible_panel(self):
        html = self.client.get("/staff/services").get_data(as_text=True)

        panel_start = html.index(f'<div class="collapse service-edit" id="service-edit-{self.service_id}">')
        name_input = html.index(f'id="service-name-{self.service_id}"')
        self.assertLess(panel_start, name_input)
        self.assertIn('name="name"', html)
        self.assertIn('name="code"', html)
        self.assertIn('name="is_active"', html)

    def test_delete_confirm_text_is_a_well_formed_attribute(self):
        html = self.client.get("/staff/services").get_data(as_text=True)

        confirms = re.findall(r'data-confirm="([^"]*)"', html)
        self.assertEqual(len(confirms), 1)
        self.assertEqual(
            confirms[0],
            "Delete service &quot;Test printing&quot;? This cannot be undone.",
        )

    def test_edit_still_saves_through_the_new_form(self):
        response = self.client.post(
            f"/staff/services/{self.service_id}/edit",
            data={"name": "Renamed printing", "code": "renamed", "is_active": "on"},
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        with app.app_context():
            service = db.session.get(Service, self.service_id)
            self.assertEqual(service.name, "Renamed printing")
            self.assertEqual(service.code, "renamed")
            self.assertTrue(service.is_active)


if __name__ == "__main__":
    unittest.main()
