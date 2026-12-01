import os
import re
import unittest

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import app, db
from models import Service, Ticket


def _ticket_rows(html):
    """Split the dashboard HTML into one chunk per always-visible ticket row.

    Each chunk runs from a ``<tr class="ticket-row">`` up to the next one, so
    it includes that row's collapsed details panel as well.
    """
    return re.split(r'<tr class="ticket-row"', html)[1:]


class StaffRushTagTests(unittest.TestCase):
    """FR-08: rush tags must be visible on the collapsed row, not only
    inside the details panel that opens on click."""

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
            db.session.add_all(
                [
                    # is_rush is set explicitly: SQLite stores the server
                    # default as the string 'false', which is truthy.
                    Ticket(
                        ticket_number=1,
                        name="Urgent Student",
                        email="urgent@example.edu",
                        student_id="2024-0001",
                        service=service,
                        sent_via="gmail",
                        doc_name="lab.pdf",
                        pages=3,
                        pages_type="all",
                        print_type="bw",
                        paper_size="letter",
                        is_rush=True,
                    ),
                    Ticket(
                        ticket_number=2,
                        name="Regular Student",
                        email="regular@example.edu",
                        student_id="2024-0002",
                        service=service,
                        sent_via="gmail",
                        doc_name="notes.pdf",
                        pages=5,
                        pages_type="all",
                        print_type="bw",
                        paper_size="letter",
                        is_rush=False,
                    ),
                ]
            )
            db.session.commit()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def _row_for(self, html, ticket_number):
        for chunk in _ticket_rows(html):
            if f'<span class="ticket-no">#{ticket_number}</span>' in chunk:
                return chunk.split('<tr class="ticket-details-row"')[0]
        raise AssertionError(f"No collapsed row found for ticket #{ticket_number}")

    def test_rush_ticket_shows_tag_on_collapsed_row(self):
        html = self.client.get("/staff").get_data(as_text=True)

        row = self._row_for(html, 1)
        self.assertIn('class="rush-tag"', row)
        self.assertRegex(row, r'class="rush-tag">\s*<svg[^>]*>.*?</svg>Rush</span>')
        self.assertIn('aria-label="Show details for ticket 1, rush order"', row)

    def test_regular_ticket_has_no_rush_tag(self):
        html = self.client.get("/staff").get_data(as_text=True)

        row = self._row_for(html, 2)
        self.assertNotIn("rush-tag", row)
        self.assertIn('aria-label="Show details for ticket 2"', row)


if __name__ == "__main__":
    unittest.main()
