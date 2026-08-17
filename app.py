from __future__ import annotations

import os
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import Flask, flash, g, jsonify, redirect, render_template, request, url_for


BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("DATABASE_PATH", str(BASE_DIR / "instance" / "livros_cruz.db")))


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "troque-esta-chave-em-producao"),
        DATABASE=str(DATABASE),
        LOAN_DAYS=14,
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def inject_globals():
        return {"today": date.today(), "current_year": date.today().year}

    register_routes(app)
    with app.app_context():
        init_db()
    return app


def db_connection() -> sqlite3.Connection:
    from flask import current_app

    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def init_db() -> None:
    db = db_connection()
    schema = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
    db.executescript(schema)
    migrate_db(db)
    count = db.execute("SELECT COUNT(*) AS total FROM niches").fetchone()["total"]
    if count == 0:
        seed_db(db)
    db.commit()


def migrate_db(db: sqlite3.Connection) -> None:
    """Atualiza bancos criados por versões anteriores sem apagar dados."""
    loan_columns = {row["name"] for row in db.execute("PRAGMA table_info(loans)")}
    if "client_id" not in loan_columns:
        db.execute("ALTER TABLE loans ADD COLUMN client_id INTEGER REFERENCES clients(id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_loans_client ON loans(client_id)")

    legacy_loans = db.execute(
        """SELECT id, borrower_name, borrower_contact FROM loans
        WHERE client_id IS NULL AND TRIM(borrower_name) <> '' ORDER BY id"""
    ).fetchall()
    for loan in legacy_loans:
        name = loan["borrower_name"].strip()
        phone = (loan["borrower_contact"] or "").strip()
        normalized = normalize_phone(phone)
        client = None
        if normalized:
            client = db.execute("SELECT id FROM clients WHERE phone_normalized = ?", (normalized,)).fetchone()
        if not client:
            client = db.execute("SELECT id FROM clients WHERE LOWER(name) = LOWER(?) LIMIT 1", (name,)).fetchone()
        if not client:
            cursor = db.execute(
                "INSERT INTO clients (name, phone, phone_normalized) VALUES (?, ?, ?)",
                (name, phone or "Não informado", normalized or None),
            )
            client_id = cursor.lastrowid
        else:
            client_id = client["id"]
        db.execute("UPDATE loans SET client_id = ? WHERE id = ?", (client_id, loan["id"]))


def seed_db(db: sqlite3.Connection) -> None:
    niches = [
        ("Literatura brasileira", "BRA-A3", "Romances e contos de autores brasileiros", "#D8A847"),
        ("Clássicos", "CLA-B1", "Obras clássicas nacionais e internacionais", "#789983"),
        ("Ciências sociais", "SOC-C2", "Sociedade, história e pensamento crítico", "#D98F70"),
        ("Ficção contemporânea", "FIC-A1", "Ficção publicada nas últimas décadas", "#9E9272"),
        ("Infantojuvenil", "INF-D1", "Livros para crianças e jovens", "#89A9A2"),
        ("Tecnologia", "TEC-E2", "Programação, dados e inovação", "#6F8C78"),
    ]
    db.executemany("INSERT INTO niches (name, code, description, color) VALUES (?, ?, ?, ?)", niches)
    niche_ids = {row["code"]: row["id"] for row in db.execute("SELECT id, code FROM niches")}
    books = [
        ("9786580309313", "Torto Arado", "Itamar Vieira Junior", "Literatura brasileira", niche_ids["BRA-A3"], 2019, 4, 3, ""),
        ("9788532508126", "A Hora da Estrela", "Clarice Lispector", "Clássicos", niche_ids["CLA-B1"], 1998, 3, 0, ""),
        ("9788534705004", "Pequeno Manual Antirracista", "Djamila Ribeiro", "Ciências sociais", niche_ids["SOC-C2"], 2019, 2, 1, ""),
        ("9788535933395", "O Avesso da Pele", "Jeferson Tenório", "Ficção contemporânea", niche_ids["FIC-A1"], 2020, 5, 4, ""),
    ]
    db.executemany(
        """INSERT INTO books
        (isbn, title, author, category, niche_id, published_year, quantity_total, quantity_available, cover_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        books,
    )
    clients = [
        ("Ana Souza", "(11) 99911-2201", "11999112201"),
        ("Paulo Lima", "(11) 99822-3302", "11998223302"),
        ("Beatriz Reis", "(11) 99733-4403", "11997334403"),
        ("Carlos Nunes", "(21) 99644-5504", "21996445504"),
        ("Lúcia Prado", "(21) 99555-6605", "21995556605"),
        ("Rafael Alves", "(21) 99466-7706", "21994667706"),
    ]
    db.executemany("INSERT INTO clients (name, phone, phone_normalized) VALUES (?, ?, ?)", clients)
    client_ids = {row["name"]: row["id"] for row in db.execute("SELECT id, name FROM clients")}
    ids = {row["isbn"]: row["id"] for row in db.execute("SELECT id, isbn FROM books")}
    sample_loans = [
        (ids["9788532508126"], "Ana Souza", "(11) 99911-2201", 6),
        (ids["9788532508126"], "Paulo Lima", "(11) 99822-3302", 9),
        (ids["9788532508126"], "Beatriz Reis", "(11) 99733-4403", 12),
        (ids["9786580309313"], "Carlos Nunes", "(21) 99644-5504", 4),
        (ids["9788534705004"], "Lúcia Prado", "(21) 99555-6605", 8),
        (ids["9788535933395"], "Rafael Alves", "(21) 99466-7706", 14),
    ]
    db.executemany(
        """INSERT INTO loans (book_id, client_id, borrower_name, borrower_contact, borrowed_at, due_date, status)
        VALUES (?, ?, ?, ?, ?, ?, 'active')""",
        [(book_id, client_ids[name], name, contact, date.today().isoformat(), (date.today() + timedelta(days=days)).isoformat())
         for book_id, name, contact, days in sample_loans],
    )


def normalize_isbn(value: str) -> str:
    return re.sub(r"[^0-9Xx]", "", value or "").upper()


def normalize_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("55") and len(digits) in (12, 13):
        digits = digits[2:]
    return digits


def valid_phone(value: str) -> bool:
    return len(normalize_phone(value)) in (10, 11)


def valid_isbn(value: str) -> bool:
    isbn = normalize_isbn(value)
    if len(isbn) == 10:
        total = sum((10 - i) * (10 if char == "X" else int(char)) for i, char in enumerate(isbn))
        return total % 11 == 0
    if len(isbn) == 13 and isbn.isdigit():
        total = sum(int(char) * (1 if i % 2 == 0 else 3) for i, char in enumerate(isbn[:12]))
        return (10 - total % 10) % 10 == int(isbn[-1])
    return False


def suggest_category(subjects: list[str]) -> str:
    text = " ".join(subjects).lower()
    rules = [
        (("juvenile", "children", "infantil", "young adult"), "Infantojuvenil"),
        (("computer", "technology", "programming", "software", "computação"), "Tecnologia"),
        (("social", "history", "sociology", "politic", "sociedade"), "Ciências sociais"),
        (("classic", "literary collections"), "Clássicos"),
        (("brazil", "brazilian", "brasil"), "Literatura brasileira"),
    ]
    for keywords, category in rules:
        if any(keyword in text for keyword in keywords):
            return category
    return "Ficção contemporânea" if any(word in text for word in ("fiction", "romance", "novel")) else "Geral"


def lookup_open_library(isbn: str) -> dict | None:
    key = f"ISBN:{isbn}"
    query = urllib.parse.urlencode({"bibkeys": key, "format": "json", "jscmd": "data"})
    req = urllib.request.Request(
        f"https://openlibrary.org/api/books?{query}",
        headers={"User-Agent": "LivrosCruz/1.0 (biblioteca local)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            import json

            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    book = payload.get(key)
    if not book:
        return None
    subjects = [item.get("name", "") for item in book.get("subjects", [])]
    publish_date = book.get("publish_date", "")
    year_match = re.search(r"\b(1[5-9]\d{2}|20\d{2})\b", publish_date)
    return {
        "isbn": isbn,
        "title": book.get("title", ""),
        "author": ", ".join(item.get("name", "") for item in book.get("authors", [])) or "Autor não informado",
        "category": suggest_category(subjects),
        "published_year": int(year_match.group(0)) if year_match else None,
        "cover_url": book.get("cover", {}).get("medium", ""),
        "subjects": subjects[:5],
    }


def availability_for(book: sqlite3.Row, db: sqlite3.Connection) -> dict:
    if book["quantity_available"] > 0:
        return {"available": True, "label": "Disponível agora", "days": 0, "date": None}
    row = db.execute(
        "SELECT MIN(due_date) AS next_date FROM loans WHERE book_id = ? AND status = 'active'",
        (book["id"],),
    ).fetchone()
    if not row or not row["next_date"]:
        return {"available": False, "label": "Sem previsão", "days": None, "date": None}
    next_date = datetime.strptime(row["next_date"], "%Y-%m-%d").date()
    days = max(0, (next_date - date.today()).days)
    label = "Disponível hoje" if days == 0 else f"Disponível em {days} dia{'s' if days != 1 else ''}"
    return {"available": False, "label": label, "days": days, "date": next_date}


def register_routes(app: Flask) -> None:
    @app.get("/")
    def dashboard():
        db = db_connection()
        stats = db.execute(
            """SELECT COALESCE(SUM(quantity_total), 0) AS total,
            COALESCE(SUM(quantity_available), 0) AS available,
            COUNT(*) AS titles FROM books"""
        ).fetchone()
        active_loans = db.execute("SELECT COUNT(*) AS total FROM loans WHERE status = 'active'").fetchone()["total"]
        niche_count = db.execute("SELECT COUNT(*) AS total FROM niches").fetchone()["total"]
        recent_books = db.execute(
            """SELECT b.*, n.code AS niche_code, n.color AS niche_color FROM books b
            LEFT JOIN niches n ON n.id = b.niche_id ORDER BY b.created_at DESC LIMIT 5"""
        ).fetchall()
        due_soon = db.execute(
            """SELECT l.*, b.title FROM loans l JOIN books b ON b.id = l.book_id
            WHERE l.status = 'active' ORDER BY l.due_date ASC LIMIT 5"""
        ).fetchall()
        return render_template(
            "dashboard.html", stats=stats, active_loans=active_loans,
            niche_count=niche_count, recent_books=recent_books, due_soon=due_soon,
        )

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/books")
    def books():
        db = db_connection()
        query = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip()
        sql = """SELECT b.*, n.name AS niche_name, n.code AS niche_code, n.color AS niche_color
                 FROM books b LEFT JOIN niches n ON n.id = b.niche_id WHERE 1=1"""
        params: list[str] = []
        if query:
            sql += " AND (b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ? OR n.code LIKE ?)"
            term = f"%{query}%"
            params.extend([term, term, term, term])
        if category:
            sql += " AND b.category = ?"
            params.append(category)
        sql += " ORDER BY b.title COLLATE NOCASE"
        rows = db.execute(sql, params).fetchall()
        items = [{**dict(row), "availability": availability_for(row, db)} for row in rows]
        niches = db.execute("SELECT * FROM niches ORDER BY name").fetchall()
        categories = db.execute("SELECT DISTINCT category FROM books ORDER BY category").fetchall()
        return render_template("books.html", books=items, niches=niches, categories=categories, query=query, category=category)

    @app.post("/books")
    def add_book():
        db = db_connection()
        isbn = normalize_isbn(request.form.get("isbn", ""))
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        category = request.form.get("category", "Geral").strip() or "Geral"
        niche_id = request.form.get("niche_id", type=int)
        quantity = max(1, request.form.get("quantity", default=1, type=int))
        if not title or not author:
            flash("Informe o título e o autor.", "error")
            return redirect(url_for("books"))
        if isbn and not valid_isbn(isbn):
            flash("O ISBN informado não é válido.", "error")
            return redirect(url_for("books"))
        existing = db.execute("SELECT id FROM books WHERE isbn = ?", (isbn,)).fetchone() if isbn else None
        if existing:
            db.execute(
                "UPDATE books SET quantity_total = quantity_total + ?, quantity_available = quantity_available + ? WHERE id = ?",
                (quantity, quantity, existing["id"]),
            )
            flash("Exemplares adicionados ao estoque do título existente.", "success")
        else:
            db.execute(
                """INSERT INTO books (isbn, title, author, category, niche_id, published_year,
                quantity_total, quantity_available, cover_url) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (isbn or None, title, author, category, niche_id, request.form.get("published_year", type=int), quantity, quantity, request.form.get("cover_url", "")),
            )
            flash("Livro cadastrado com sucesso.", "success")
        db.commit()
        return redirect(url_for("books"))

    @app.post("/books/<int:book_id>/stock")
    def update_stock(book_id: int):
        db = db_connection()
        delta = request.form.get("delta", type=int)
        book = db.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book or delta is None:
            flash("Livro ou quantidade inválida.", "error")
        elif book["quantity_total"] + delta < 0 or book["quantity_available"] + delta < 0:
            flash("Não é possível reduzir abaixo da quantidade emprestada.", "error")
        else:
            db.execute(
                "UPDATE books SET quantity_total = quantity_total + ?, quantity_available = quantity_available + ? WHERE id = ?",
                (delta, delta, book_id),
            )
            db.commit()
            flash("Estoque atualizado.", "success")
        return redirect(url_for("books"))

    @app.get("/scan")
    def scan():
        niches = db_connection().execute("SELECT * FROM niches ORDER BY name").fetchall()
        return render_template("scan.html", niches=niches)

    @app.get("/api/isbn/<isbn>")
    def api_isbn(isbn: str):
        isbn = normalize_isbn(isbn)
        if not valid_isbn(isbn):
            return jsonify({"ok": False, "message": "ISBN inválido."}), 400
        existing = db_connection().execute("SELECT id, title FROM books WHERE isbn = ?", (isbn,)).fetchone()
        if existing:
            return jsonify({"ok": False, "message": f"Este ISBN já pertence a “{existing['title']}”.", "existing_id": existing["id"]}), 409
        result = lookup_open_library(isbn)
        if not result:
            return jsonify({"ok": False, "message": "Livro não encontrado. Você pode preencher os dados manualmente."}), 404
        niche = db_connection().execute("SELECT id, code FROM niches WHERE name = ?", (result["category"],)).fetchone()
        result["niche_id"] = niche["id"] if niche else None
        result["niche_code"] = niche["code"] if niche else "A definir"
        return jsonify({"ok": True, "book": result})

    @app.get("/api/books/<int:book_id>/availability")
    def api_book_availability(book_id: int):
        db = db_connection()
        book = db.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book:
            return jsonify({"ok": False, "message": "Livro não encontrado."}), 404
        active_loans = db.execute(
            """SELECT l.borrowed_at, l.due_date, COALESCE(c.name, l.borrower_name) AS client_name
            FROM loans l LEFT JOIN clients c ON c.id = l.client_id
            WHERE l.book_id = ? AND l.status = 'active' ORDER BY l.due_date""",
            (book_id,),
        ).fetchall()
        info = availability_for(book, db)
        return jsonify({
            "ok": True,
            "book": {"id": book["id"], "title": book["title"], "author": book["author"]},
            "quantity_total": book["quantity_total"],
            "quantity_available": book["quantity_available"],
            "availability": {
                "available": info["available"], "label": info["label"],
                "date": info["date"].isoformat() if info["date"] else None,
            },
            "today": date.today().isoformat(),
            "loans": [dict(row) for row in active_loans],
        })

    @app.route("/clients", methods=["GET", "POST"])
    def clients():
        db = db_connection()
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            notes = request.form.get("notes", "").strip()
            if not name or not valid_phone(phone):
                flash("Informe o nome e um celular válido com DDD.", "error")
                return redirect(url_for("clients"))
            normalized = normalize_phone(phone)
            existing = db.execute("SELECT id, name FROM clients WHERE phone_normalized = ?", (normalized,)).fetchone()
            if existing:
                flash(f"Este celular já pertence a {existing['name']}.", "error")
                return redirect(url_for("client_detail", client_id=existing["id"]))
            cursor = db.execute(
                "INSERT INTO clients (name, phone, phone_normalized, notes) VALUES (?, ?, ?, ?)",
                (name, phone, normalized, notes),
            )
            db.commit()
            flash("Cliente cadastrado com sucesso.", "success")
            return redirect(url_for("client_detail", client_id=cursor.lastrowid))

        query = request.args.get("q", "").strip()
        params: list[str] = []
        where = ""
        if query:
            digits = normalize_phone(query)
            where = "WHERE c.name LIKE ? OR c.phone LIKE ?"
            term = f"%{query}%"
            params = [term, f"%{digits}%" if digits else term]
        rows = db.execute(
            f"""SELECT c.*,
            SUM(CASE WHEN l.status = 'active' THEN 1 ELSE 0 END) AS active_loans,
            COUNT(l.id) AS total_loans
            FROM clients c LEFT JOIN loans l ON l.client_id = c.id
            {where} GROUP BY c.id ORDER BY c.name COLLATE NOCASE""",
            params,
        ).fetchall()
        return render_template("clients.html", clients=rows, query=query)

    @app.get("/clients/<int:client_id>")
    def client_detail(client_id: int):
        db = db_connection()
        client = db.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
        if not client:
            flash("Cliente não encontrado.", "error")
            return redirect(url_for("clients"))
        active = db.execute(
            """SELECT l.*, b.title, b.author, n.code AS niche_code FROM loans l
            JOIN books b ON b.id = l.book_id LEFT JOIN niches n ON n.id = b.niche_id
            WHERE l.client_id = ? AND l.status = 'active' ORDER BY l.due_date""",
            (client_id,),
        ).fetchall()
        history = db.execute(
            """SELECT l.*, b.title, b.author FROM loans l JOIN books b ON b.id = l.book_id
            WHERE l.client_id = ? AND l.status = 'returned' ORDER BY l.returned_at DESC, l.id DESC""",
            (client_id,),
        ).fetchall()
        return render_template("client_detail.html", client=client, active=active, history=history)

    @app.get("/api/clients")
    def api_clients():
        db = db_connection()
        query = request.args.get("q", "").strip()
        if len(query) < 2:
            return jsonify({"ok": True, "clients": []})
        digits = normalize_phone(query)
        term = f"%{query}%"
        rows = db.execute(
            """SELECT c.id, c.name, c.phone,
            SUM(CASE WHEN l.status = 'active' THEN 1 ELSE 0 END) AS active_loans
            FROM clients c LEFT JOIN loans l ON l.client_id = c.id
            WHERE c.name LIKE ? OR c.phone_normalized LIKE ?
            GROUP BY c.id ORDER BY c.name COLLATE NOCASE LIMIT 8""",
            (term, f"%{digits}%" if digits else term),
        ).fetchall()
        return jsonify({"ok": True, "clients": [dict(row) for row in rows]})

    @app.get("/loans")
    def loans():
        db = db_connection()
        active = db.execute(
            """SELECT l.*, b.title, b.author, n.code AS niche_code,
            COALESCE(c.name, l.borrower_name) AS client_name,
            COALESCE(c.phone, l.borrower_contact) AS client_phone
            FROM loans l JOIN books b ON b.id = l.book_id
            LEFT JOIN niches n ON n.id = b.niche_id LEFT JOIN clients c ON c.id = l.client_id
            WHERE l.status = 'active' ORDER BY l.due_date"""
        ).fetchall()
        history = db.execute(
            """SELECT l.*, b.title, COALESCE(c.name, l.borrower_name) AS client_name
            FROM loans l JOIN books b ON b.id = l.book_id LEFT JOIN clients c ON c.id = l.client_id
            WHERE l.status = 'returned' ORDER BY l.returned_at DESC LIMIT 20"""
        ).fetchall()
        return render_template("loans.html", active=active, history=history)

    @app.route("/loans/new", methods=["GET", "POST"])
    def new_loan():
        db = db_connection()
        selected_book_id = request.values.get("book_id", type=int)
        selected_client_id = request.values.get("client_id", type=int)
        if request.method == "POST":
            book = db.execute("SELECT * FROM books WHERE id = ?", (selected_book_id,)).fetchone()
            days = max(1, min(90, request.form.get("loan_days", default=app.config["LOAN_DAYS"], type=int)))
            client = db.execute("SELECT * FROM clients WHERE id = ?", (selected_client_id,)).fetchone() if selected_client_id else None

            if not client:
                new_name = request.form.get("new_client_name", "").strip()
                new_phone = request.form.get("new_client_phone", "").strip()
                if not new_name or not valid_phone(new_phone):
                    flash("Selecione um cliente existente ou informe nome e celular válidos.", "error")
                    return redirect(url_for("new_loan", book_id=selected_book_id or ""))
                normalized = normalize_phone(new_phone)
                client = db.execute("SELECT * FROM clients WHERE phone_normalized = ?", (normalized,)).fetchone()
                if not client:
                    cursor = db.execute(
                        "INSERT INTO clients (name, phone, phone_normalized) VALUES (?, ?, ?)",
                        (new_name, new_phone, normalized),
                    )
                    client = db.execute("SELECT * FROM clients WHERE id = ?", (cursor.lastrowid,)).fetchone()

            if not book:
                flash("Selecione um livro.", "error")
            elif book["quantity_available"] <= 0:
                info = availability_for(book, db)
                flash(f"Livro indisponível. {info['label']}.", "error")
            else:
                borrowed_at = date.today()
                due_date = borrowed_at + timedelta(days=days)
                db.execute(
                    """INSERT INTO loans
                    (book_id, client_id, borrower_name, borrower_contact, borrowed_at, due_date, status)
                    VALUES (?, ?, ?, ?, ?, ?, 'active')""",
                    (book["id"], client["id"], client["name"], client["phone"], borrowed_at.isoformat(), due_date.isoformat()),
                )
                db.execute("UPDATE books SET quantity_available = quantity_available - 1 WHERE id = ?", (book["id"],))
                db.commit()
                flash(f"Locação registrada. Devolução prevista para {due_date.strftime('%d/%m/%Y')}.", "success")
                return redirect(url_for("client_detail", client_id=client["id"]))

        available_books = db.execute(
            "SELECT id, title, author, quantity_available FROM books WHERE quantity_available > 0 ORDER BY title"
        ).fetchall()
        selected_client = db.execute("SELECT * FROM clients WHERE id = ?", (selected_client_id,)).fetchone() if selected_client_id else None
        return render_template(
            "loan_form.html", available_books=available_books,
            selected_book_id=selected_book_id, selected_client=selected_client,
        )

    @app.post("/loans/<int:loan_id>/return")
    def return_loan(loan_id: int):
        db = db_connection()
        loan = db.execute("SELECT * FROM loans WHERE id = ? AND status = 'active'", (loan_id,)).fetchone()
        if not loan:
            flash("Empréstimo ativo não encontrado.", "error")
        else:
            db.execute("UPDATE loans SET status = 'returned', returned_at = ? WHERE id = ?", (date.today().isoformat(), loan_id))
            db.execute("UPDATE books SET quantity_available = quantity_available + 1 WHERE id = ?", (loan["book_id"],))
            db.commit()
            flash("Devolução registrada e exemplar liberado.", "success")
        if loan and loan["client_id"]:
            return redirect(url_for("client_detail", client_id=loan["client_id"]))
        return redirect(url_for("loans"))

    @app.route("/niches", methods=["GET", "POST"])
    def niches():
        db = db_connection()
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            code = request.form.get("code", "").strip().upper()
            if not name or not code:
                flash("Informe nome e código do nicho.", "error")
            else:
                try:
                    db.execute(
                        "INSERT INTO niches (name, code, description, color) VALUES (?, ?, ?, ?)",
                        (name, code, request.form.get("description", "").strip(), request.form.get("color", "#789983")),
                    )
                    db.commit()
                    flash("Nicho criado com sucesso.", "success")
                except sqlite3.IntegrityError:
                    flash("Já existe um nicho com esse nome ou código.", "error")
            return redirect(url_for("niches"))
        rows = db.execute(
            """SELECT n.*, COUNT(b.id) AS titles, COALESCE(SUM(b.quantity_total), 0) AS copies
            FROM niches n LEFT JOIN books b ON b.niche_id = n.id GROUP BY n.id ORDER BY n.code"""
        ).fetchall()
        return render_template("niches.html", niches=rows)


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
