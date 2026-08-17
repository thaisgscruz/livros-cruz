import tempfile
import unittest
import sqlite3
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
        for path in ("/", "/books", "/scan", "/clients", "/loans", "/loans/new", "/niches"):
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

        manual = self.client.post("/books", data={
            "title": "Livro sem ISBN", "author": "Autora Teste", "category": "Geral", "quantity": "1",
        }, follow_redirects=True)
        self.assertEqual(manual.status_code, 200)
        self.assertIn(b"Livro sem ISBN", manual.data)

    def test_client_registration_search_and_detail(self):
        response = self.client.post("/clients", data={
            "name": "Marina Costa", "phone": "(31) 99999-8877", "notes": "Cliente de teste",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Marina Costa", response.data)
        search = self.client.get("/api/clients?q=99999")
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.get_json()["clients"][0]["name"], "Marina Costa")

    def test_loan_and_return_updates_stock(self):
        with self.app.app_context():
            from app import db_connection
            db = db_connection()
            book = db.execute("SELECT id, quantity_available FROM books WHERE quantity_available > 0 LIMIT 1").fetchone()
            starting = book["quantity_available"]
            book_id = book["id"]
            client_id = db.execute("SELECT id FROM clients LIMIT 1").fetchone()["id"]
        response = self.client.post("/loans/new", data={"book_id": book_id, "client_id": client_id, "loan_days": 7})
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            from app import db_connection
            db = db_connection()
            after_loan = db.execute("SELECT quantity_available FROM books WHERE id = ?", (book_id,)).fetchone()[0]
            loan_id = db.execute("SELECT id FROM loans WHERE book_id = ? AND client_id = ? ORDER BY id DESC", (book_id, client_id)).fetchone()[0]
        self.assertEqual(after_loan, starting - 1)
        self.client.post(f"/loans/{loan_id}/return")
        with self.app.app_context():
            from app import db_connection
            returned = db_connection().execute("SELECT quantity_available FROM books WHERE id = ?", (book_id,)).fetchone()[0]
        self.assertEqual(returned, starting)

    def test_new_loan_can_create_client_and_availability_calendar_data(self):
        with self.app.app_context():
            from app import db_connection
            db = db_connection()
            book = db.execute("SELECT id FROM books WHERE quantity_available > 0 LIMIT 1").fetchone()
            book_id = book["id"]
        response = self.client.post("/loans/new", data={
            "book_id": book_id, "new_client_name": "Cliente Novo",
            "new_client_phone": "(31) 98888-7766", "loan_days": 14,
        })
        self.assertEqual(response.status_code, 302)
        availability = self.client.get(f"/api/books/{book_id}/availability")
        payload = availability.get_json()
        self.assertEqual(availability.status_code, 200)
        self.assertTrue(payload["ok"])
        self.assertTrue(any(item["client_name"] == "Cliente Novo" for item in payload["loans"]))

    def test_existing_database_is_migrated_without_losing_loan_history(self):
        legacy_dir = tempfile.TemporaryDirectory()
        try:
            legacy_path = Path(legacy_dir.name) / "legacy.db"
            db = sqlite3.connect(legacy_path)
            db.executescript("""
                CREATE TABLE niches (id INTEGER PRIMARY KEY, name TEXT UNIQUE, code TEXT UNIQUE,
                    description TEXT DEFAULT '', color TEXT DEFAULT '#789983', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE books (id INTEGER PRIMARY KEY, isbn TEXT UNIQUE, title TEXT NOT NULL,
                    author TEXT NOT NULL, category TEXT DEFAULT 'Geral', niche_id INTEGER, published_year INTEGER,
                    quantity_total INTEGER DEFAULT 1, quantity_available INTEGER DEFAULT 0, cover_url TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE loans (id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL, borrower_name TEXT NOT NULL,
                    borrower_contact TEXT DEFAULT '', borrowed_at TEXT NOT NULL, due_date TEXT NOT NULL,
                    returned_at TEXT, status TEXT DEFAULT 'active', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
                INSERT INTO niches (id, name, code) VALUES (1, 'Geral', 'GER-A1');
                INSERT INTO books (id, title, author, quantity_total, quantity_available) VALUES (1, 'Livro Antigo', 'Autor', 1, 0);
                INSERT INTO loans (book_id, borrower_name, borrower_contact, borrowed_at, due_date, status)
                    VALUES (1, 'Cliente Legado', '(31) 97777-6655', '2026-08-01', '2026-08-15', 'active');
            """)
            db.commit()
            db.close()
            migrated_app = create_app({"TESTING": True, "DATABASE": str(legacy_path), "SECRET_KEY": "test"})
            with migrated_app.app_context():
                from app import db_connection
                migrated = db_connection().execute(
                    "SELECT c.name, c.phone, l.client_id FROM loans l JOIN clients c ON c.id = l.client_id"
                ).fetchone()
                self.assertEqual(migrated["name"], "Cliente Legado")
                self.assertEqual(migrated["phone"], "(31) 97777-6655")
                self.assertIsNotNone(migrated["client_id"])
        finally:
            legacy_dir.cleanup()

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
