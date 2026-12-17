
import sqlite3
from functools import wraps

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    render_template_string,
    session
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# =====================================
# KONFIGURASI APLIKASI
# =====================================

app = Flask(__name__)
app.secret_key = "kasir-rumah-makan-secret"

DATABASE = "kasir.db"


# =====================================
# AKUN PENGGUNA
# =====================================

USERS = {
    "admin": {
        "password": generate_password_hash("admin123"),
        "role": "admin"
    },

    "kasir": {
        "password": generate_password_hash("kasir123"),
        "role": "kasir"
    }
}


# =====================================
# PROTEKSI LOGIN
# =====================================

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):

        if "username" not in session:
            return redirect(url_for("login"))

        return f(*args, **kwargs)

    return wrapper


# =====================================
# PROTEKSI KHUSUS ADMIN
# =====================================

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):

        if "username" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "admin":
            flash("Akses ditolak! Khusus Admin.")
            return redirect(url_for("index"))

        return f(*args, **kwargs)

    return wrapper


# =====================================
# KONEKSI DATABASE
# =====================================

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# =====================================
# MEMBUAT TABEL DATABASE
# =====================================

def init_db():

    with get_db() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price INTEGER NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                total INTEGER NOT NULL,
                payment INTEGER NOT NULL,
                change_amount INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS transaction_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                price INTEGER NOT NULL,
                quantity INTEGER NOT NULL
            )
        """)

        count = conn.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        if count == 0:

            menus = [
                ("Nasi Goreng", 15000),
                ("Mie Goreng", 12000),
                ("Ayam Geprek", 18000),
                ("Es Teh", 5000),
                ("Es Jeruk", 7000)
            ]

            conn.executemany(
                "INSERT INTO products (name, price) VALUES (?, ?)",
                menus
            )


# =====================================
# HALAMAN LOGIN
# =====================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "")
        password = request.form.get("password", "")

        user = USERS.get(username)

        if user and check_password_hash(
            user["password"], password
        ):

            session.clear()
            session["username"] = username
            session["role"] = user["role"]

            return redirect(url_for("index"))

        flash("Username atau password salah!")

    return render_template("login.html")


# =====================================
# LOGOUT
# =====================================

@app.route("/logout")
def logout():

    session.clear()

    flash("Berhasil logout.")

    return redirect(url_for("login"))


# =====================================
# DASHBOARD
# =====================================

@app.route("/")
@login_required
def index():

    with get_db() as conn:

        products = conn.execute(
            "SELECT * FROM products ORDER BY id DESC"
        ).fetchall()

        sales = conn.execute(
            "SELECT COALESCE(SUM(total), 0) FROM transactions"
        ).fetchone()[0]

        count = conn.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]

    return render_template(
        "index.html",
        products=products,
        sales=sales,
        count=count,
        session_username=session.get("username"),
        session_role=session.get("role")
    )


# =====================================
# TAMBAH MENU (ADMIN)
# =====================================

@app.route("/product", methods=["POST"])
@admin_required
def add_product():

    name = request.form.get("name", "").strip()

    try:
        price = int(request.form.get("price", 0))
    except ValueError:
        price = 0

    if not name or price <= 0:

        flash("Nama dan harga menu harus valid.")

        return redirect(url_for("index"))

    with get_db() as conn:

        conn.execute(
            "INSERT INTO products (name, price) VALUES (?, ?)",
            (name, price)
        )

    flash("Menu berhasil ditambahkan!")

    return redirect(url_for("index"))


# =====================================
# HAPUS MENU (ADMIN)
# =====================================

@app.route("/delete/<int:product_id>", methods=["POST"])
@admin_required
def delete_product(product_id):

    with get_db() as conn:

        conn.execute(
            "DELETE FROM products WHERE id = ?",
            (product_id,)
        )

    flash("Menu berhasil dihapus!")

    return redirect(url_for("index"))


# =====================================
# PROSES TRANSAKSI (ADMIN & KASIR)
# =====================================

@app.route("/checkout", methods=["POST"])
@login_required
def checkout():

    with get_db() as conn:

        products = conn.execute(
            "SELECT * FROM products"
        ).fetchall()

        items = []
        total = 0

        for product in products:

            try:
                qty = int(
                    request.form.get(
                        f"qty_{product['id']}", 0
                    )
                )
            except ValueError:
                qty = 0

            if qty < 0:

                flash("Jumlah produk tidak valid.")

                return redirect(url_for("index"))

            if qty > 0:

                subtotal = product["price"] * qty

                total += subtotal

                items.append((
                    product["name"],
                    product["price"],
                    qty
                ))

        try:
            payment = int(request.form.get("payment", 0))
        except ValueError:
            payment = 0

        if not items:

            flash("Pilih menu terlebih dahulu.")

            return redirect(url_for("index"))

        if payment < total:

            flash("Uang pembayaran tidak mencukupi.")

            return redirect(url_for("index"))

        change = payment - total

        cursor = conn.execute("""
            INSERT INTO transactions
            (total, payment, change_amount)
            VALUES (?, ?, ?)
        """, (total, payment, change))

        transaction_id = cursor.lastrowid

        for name, price, qty in items:

            conn.execute("""
                INSERT INTO transaction_items
                (transaction_id, product_name, price, quantity)
                VALUES (?, ?, ?, ?)
            """, (transaction_id, name, price, qty))

    return render_template_string("""
    <!DOCTYPE html>
    <html lang="id">
    <head>
        <meta charset="UTF-8">
        <title>Transaksi Berhasil</title>

        <style>
            body {
                font-family: Arial;
                background: #f1f5f9;
                text-align: center;
                padding: 50px;
            }

            .card {
                background: white;
                padding: 30px;
                border-radius: 12px;
                max-width: 450px;
                margin: auto;
            }

            h1 {
                color: #0f766e;
            }

            a {
                display: inline-block;
                background: #0f766e;
                color: white;
                padding: 12px 20px;
                text-decoration: none;
                border-radius: 6px;
            }
        </style>
    </head>

    <body>

        <div class="card">

            <h1>Transaksi Berhasil!</h1>

            <p>Nomor Transaksi: {{ id }}</p>

            <p>Total:
                Rp {{ "{:,.0f}".format(total) }}
            </p>

            <p>Pembayaran:
                Rp {{ "{:,.0f}".format(payment) }}
            </p>

            <h2>Kembalian:
                Rp {{ "{:,.0f}".format(change) }}
            </h2>

            <a href="/">Kembali ke Kasir</a>

        </div>

    </body>
    </html>
    """,
    id=transaction_id,
    total=total,
    payment=payment,
    change=change)


# =====================================
# RIWAYAT TRANSAKSI (ADMIN)
# =====================================

@app.route("/history")
@admin_required
def history():

    with get_db() as conn:

        transactions = conn.execute("""
            SELECT * FROM transactions
            ORDER BY id DESC
        """).fetchall()

    return render_template_string("""
    <!DOCTYPE html>
    <html lang="id">

    <head>
        <meta charset="UTF-8">
        <title>Riwayat Transaksi</title>

        <style>
            body {
                font-family: Arial;
                background: #f1f5f9;
                padding: 30px;
            }

            .card {
                background: white;
                padding: 25px;
                border-radius: 12px;
            }

            table {
                width: 100%;
                border-collapse: collapse;
            }

            th, td {
                padding: 12px;
                border-bottom: 1px solid #ddd;
                text-align: left;
            }

            a {
                color: #0f766e;
            }
        </style>
    </head>

    <body>

        <div class="card">

            <h2>Riwayat Transaksi</h2>

            <table>

                <tr>
                    <th>ID</th>
                    <th>Total</th>
                    <th>Pembayaran</th>
                    <th>Kembalian</th>
                    <th>Tanggal</th>
                </tr>

                {% for t in transactions %}

                <tr>
                    <td>{{ t.id }}</td>

                    <td>
                        Rp {{ "{:,.0f}".format(t.total) }}
                    </td>

                    <td>
                        Rp {{ "{:,.0f}".format(t.payment) }}
                    </td>

                    <td>
                        Rp {{ "{:,.0f}".format(t.change_amount) }}
                    </td>

                    <td>{{ t.created_at }}</td>
                </tr>

                {% else %}

                <tr>
                    <td colspan="5">
                        Belum ada transaksi.
                    </td>
                </tr>

                {% endfor %}

            </table>

            <br>

            <a href="/">Kembali ke Dashboard</a>

        </div>

    </body>
    </html>
    """, transactions=transactions)


# =====================================
# MENJALANKAN APLIKASI
# =====================================

init_db()

if __name__ == "__main__":
    app.run(debug=True)
