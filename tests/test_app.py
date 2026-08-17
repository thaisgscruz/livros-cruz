import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app


class LivrosCruzTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test",
            "DATABASE": str(Path(self.tmp.name) / "test.db"),
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_main_pages_open(self):
        for path in ("/", "/books", "/scan", "/loans", "/niches"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(b"Livros Cruz", response.data)
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json(), {"status": "ok"})

    def test_add_book_and_adjust_stock(self):
        response = self.client.post("/books", data={
            "isbn": "9788535914849",
            "title": "Leite Derramado",
            "author": "Chico Buarque",
            "category": "Literatura brasileira",
            "quantity": "2",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Leite Derramado".encode(), response.data)

    def test_loan_and_return_updates_stock(self):
        with self.app.app_context():
            from app import db_connection
            db = db_connection()
            book = db.execute("SELECT id, quantity_available FROM books WHERE quantity_available > 0 LIMIT 1").fetchone()
            starting = book["quantity_available"]
            book_id = book["id"]
        self.client.post("/loans", data={"book_id": book_id, "borrower_name": "Leitora Teste", "loan_days": 7})
        with self.app.app_context():
            from app import db_connection
            db = db_connection()
            after_loan = db.execute("SELECT quantity_available FROM books WHERE id = ?", (book_id,)).fetchone()[0]
            loan_id = db.execute("SELECT id FROM loans WHERE borrower_name = 'Leitora Teste'").fetchone()[0]
        self.assertEqual(after_loan, starting - 1)
        self.client.post(f"/loans/{loan_id}/return")
        with self.app.app_context():
            from app import db_connection
            returned = db_connection().execute("SELECT quantity_available FROM books WHERE id = ?", (book_id,)).fetchone()[0]
        self.assertEqual(returned, starting)

    @patch("app.lookup_open_library")
    def test_isbn_api(self, lookup):
        lookup.return_value = {
            "isbn": "9788535914849", "title": "Leite Derramado", "author": "Chico Buarque",
            "category": "Literatura brasileira", "published_year": 2009, "cover_url": "", "subjects": [],
        }
        response = self.client.get("/api/isbn/9788535914849")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["book"]["title"], "Leite Derramado")


if __name__ == "__main__":
    unittest.main()
