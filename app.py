from datetime import datetime
import sqlite3
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "plantas_store.db"

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.secret_key = "cambiar_esta_clave_a_una_segura"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    if DB_PATH.exists():
        return

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)
    cursor.execute("""
    CREATE TABLE products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT NOT NULL,
        price REAL NOT NULL,
        image TEXT NOT NULL
    )
    """)
    cursor.execute("""
    CREATE TABLE orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        total REAL NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
    """)
    cursor.execute("""
    CREATE TABLE order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        price REAL NOT NULL,
        FOREIGN KEY(order_id) REFERENCES orders(id),
        FOREIGN KEY(product_id) REFERENCES products(id)
    )
    """)

    products = [
        (
            "Monstera Deliciosa",
            "Planta tropical de hojas grandes, ideal para interiores con luz indirecta.",
            48.90,
            "https://images.unsplash.com/photo-1501004318641-b39e6451bec6?auto=format&fit=crop&w=800&q=80",
        ),
        (
            "Potos Dorado",
            "Fácil de mantener y perfecto para colgar o colocar en estanterías.",
            18.50,
            "https://images.unsplash.com/photo-1511884642898-8b7ca911f82b?auto=format&fit=crop&w=800&q=80",
        ),
        (
            "Cactus Mixto",
            "Selección de cactáceas resistentes para decorar con poco riego.",
            24.00,
            "https://images.unsplash.com/photo-1519681393784-d120267933ba?auto=format&fit=crop&w=800&q=80",
        ),
        (
            "Suculenta Armónica",
            "Pequeña y compacta, perfecta para escritorios o mesas pequeñas.",
            15.00,
            "https://images.unsplash.com/photo-1536576409627-70ffaf8f961d?auto=format&fit=crop&w=800&q=80",
        ),
        (
            "Helecho Sansevieria",
            "Purifica el aire y crece bien en ambientes de baja luminosidad.",
            32.00,
            "https://images.unsplash.com/photo-1512453979798-5ea266f8880c?auto=format&fit=crop&w=800&q=80",
        ),
    ]
    cursor.executemany(
        "INSERT INTO products (name, description, price, image) VALUES (?, ?, ?, ?)",
        products,
    )

    conn.commit()
    conn.close()


def query_db(query, args=(), one=False):
    conn = get_db_connection()
    cursor = conn.execute(query, args)
    rows = cursor.fetchall()
    conn.close()
    return rows[0] if one and rows else rows


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return query_db("SELECT id, email, name FROM users WHERE id = ?", (user_id,), one=True)


def get_cart():
    return session.setdefault("cart", {})


def save_cart(cart):
    session["cart"] = cart


def cart_items():
    cart = get_cart()
    product_ids = [int(pid) for pid in cart.keys()]
    if not product_ids:
        return []
    placeholders = ",".join("?" for _ in product_ids)
    products = query_db(f"SELECT * FROM products WHERE id IN ({placeholders})", tuple(product_ids))
    items = []
    for product in products:
        quantity = cart.get(str(product["id"]), 0)
        items.append({
            "product": product,
            "quantity": quantity,
            "subtotal": quantity * product["price"],
        })
    return items


def login_required():
    if not session.get("user_id"):
        flash("Debes iniciar sesión para continuar.", "warning")
        return redirect(url_for("login"))


@app.context_processor
def inject_cart_data():
    cart = get_cart()
    return {
        "cart_count": sum(cart.values()),
        "current_user": current_user(),
    }


@app.route("/")
def index():
    return redirect(url_for("catalogo"))


@app.route("/catalogo")
def catalogo():
    products = query_db("SELECT * FROM products")
    return render_template("catalog.html", products=products)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"].strip()
        user = query_db("SELECT * FROM users WHERE email = ?", (email,), one=True)
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            flash(f"Bienvenido, {user['name']}.", "success")
            return redirect(url_for("catalogo"))
        flash("Correo o contraseña incorrectos.", "error")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"].strip()
        if not name or not email or not password:
            flash("Completa todos los campos.", "warning")
            return redirect(url_for("register"))
        existing = query_db("SELECT id FROM users WHERE email = ?", (email,), one=True)
        if existing:
            flash("Ya existe un usuario con ese correo.", "warning")
            return redirect(url_for("register"))
        password_hash = generate_password_hash(password)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (email, password_hash, name, created_at) VALUES (?, ?, ?, ?)",
            (email, password_hash, name, datetime.utcnow().isoformat()),
        )
        conn.commit()
        conn.close()
        flash("Registro exitoso. Ya puedes iniciar sesión.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("Has cerrado sesión.", "info")
    return redirect(url_for("index"))


@app.route("/agregar_al_carrito/<int:product_id>", methods=["POST"])
def agregar_al_carrito(product_id):
    quantity = int(request.form.get("quantity", 1))
    if quantity < 1:
        quantity = 1
    cart = get_cart()
    cart[str(product_id)] = cart.get(str(product_id), 0) + quantity
    save_cart(cart)
    flash("Producto agregado al carrito.", "success")
    return redirect(url_for("catalogo"))


@app.route("/carrito", methods=["GET", "POST"])
def carrito():
    if request.method == "POST":
        cart = get_cart()
        for product_id, quantity in request.form.items():
            if not product_id.startswith("qty_"):
                continue
            pid = product_id.replace("qty_", "")
            amount = int(quantity)
            if amount <= 0:
                cart.pop(pid, None)
            else:
                cart[pid] = amount
        save_cart(cart)
        flash("El carrito se ha actualizado.", "success")
        return redirect(url_for("carrito"))

    items = cart_items()
    total = sum(item["subtotal"] for item in items)
    return render_template("cart.html", items=items, total=total)


@app.route("/checkout", methods=["POST"])
def checkout():
    if not session.get("user_id"):
        flash("Debes iniciar sesión antes de finalizar la compra.", "warning")
        return redirect(url_for("login"))

    items = cart_items()
    if not items:
        flash("El carrito está vacío.", "warning")
        return redirect(url_for("catalogo"))

    total = sum(item["subtotal"] for item in items)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO orders (user_id, total, created_at) VALUES (?, ?, ?)",
        (session["user_id"], total, datetime.utcnow().isoformat()),
    )
    order_id = cursor.lastrowid
    for item in items:
        cursor.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
            (order_id, item["product"]["id"], item["quantity"], item["product"]["price"]),
        )
    conn.commit()
    conn.close()
    session.pop("cart", None)
    flash("Compra realizada con éxito. Gracias por tu pedido.", "success")
    return redirect(url_for("orders"))


@app.route("/mis_compras")
def orders():
    if not session.get("user_id"):
        flash("Debes iniciar sesión para ver tus compras.", "warning")
        return redirect(url_for("login"))

    orders = query_db(
        "SELECT id, total, created_at FROM orders WHERE user_id = ? ORDER BY created_at DESC", (session["user_id"],)
    )
    orders_with_items = []
    for order in orders:
        items = query_db(
            "SELECT p.name, oi.quantity, oi.price FROM order_items oi JOIN products p ON oi.product_id = p.id WHERE oi.order_id = ?",
            (order["id"],),
        )
        orders_with_items.append({"order": order, "items": items})

    return render_template("orders.html", orders=orders_with_items)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
