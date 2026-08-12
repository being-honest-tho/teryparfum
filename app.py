#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TERYPARFUM — Boutique en ligne d'extrait de parfum (style Sephora / Dior).
Flux : vitrine -> panier (plusieurs articles) -> commande (adresse de
livraison + méthode de paiement) -> confirmation. Livraison 24-48 h partout
au Québec. Paiement : carte bancaire, virement ou espèces (remise en main
propre). Les montants sont toujours recalculés côté serveur.
"""
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime
from functools import wraps

from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "tery.db")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
PORT = int(os.environ.get("PORT", "8790"))

# Statuts administrés (colonne admin_status des commandes)
ADMIN_STATUS = {
    "nouvelle": "Nouvelle",
    "expediee": "Expédiée",
    "annulee": "Annulée",
}


def load_config():
    cfg = {"secret_key": "", "admin_user": "admin", "admin_password_hash": ""}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    return cfg


def ensure_config():
    """Crée config.json au premier lancement (clé secrète + compte admin)."""
    cfg = load_config()
    changed = False
    if not cfg.get("secret_key"):
        cfg["secret_key"] = secrets.token_hex(32)
        changed = True
    if not cfg.get("admin_password_hash"):
        cfg["admin_user"] = cfg.get("admin_user") or "admin"
        cfg["admin_password_hash"] = generate_password_hash("admin123")
        changed = True
    if changed:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    return cfg

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# ── Marque ──────────────────────────────────────────────────────────────
COMPANY = "TeryParfum"
COMPANY_EMAIL = "contact@teryparfum.ca"
COMPANY_CITY = "Montréal, Québec, Canada"
SHIPPING_DELAY = "Livraison 24 à 48 h partout au Québec"
SHIPPING_FEE = 9.95
FREE_SHIPPING_THRESHOLD = 150.0

PRODUCT_NAME = "Extrait de Parfum — Signature"
PRODUCT_TAGLINE = "Un parfum magnifique pour la sortie."
PRODUCT_DESC = (
    "L'extrait de parfum pour l'extérieur et les grandes sorties : "
    "soirées gala, mariages, événements et boîtes de nuit."
)
CONCENTRATION = 30  # % d'essences de parfum (extrait de parfum)

# Formats disponibles (ml) et prix unitaires — le panier est indexé par clé
PRODUCT_SIZES = [
    {"key": "100", "label": "100 ml", "price": 37.0},
    {"key": "50", "label": "50 ml", "price": 19.0},
    {"key": "30", "label": "30 ml", "price": 12.0},
]
SIZE_BY_KEY = {s["key"]: s for s in PRODUCT_SIZES}
PRODUCT_PRICE = PRODUCT_SIZES[0]["price"]  # prix par défaut (100 ml, CAD)

NOTES = {
    "tete": {
        "name": "Notes de tête",
        "subtitle": "L'éclat des premières minutes",
        "notes": ["Bergamote de Calabre", "Mandarine verte", "Poivre rose"],
    },
    "coeur": {
        "name": "Notes de cœur",
        "subtitle": "L'âme du parfum",
        "notes": ["Lavande de Provence", "Iris poudré", "Jasmin sambac"],
    },
    "fond": {
        "name": "Notes de fond",
        "subtitle": "L'empreinte, jusqu'à 6 h",
        "notes": ["Bois de santal", "Ambre doré", "Musc blanc", "Vanille bourbon"],
    },
}

TENUE = "6 heures"            # tenue sur la peau (mise en avant)
SILLAGE = "Intense et élégant"

BANK_DETAILS = {
    "beneficiaire": "TeryParfum Inc.",
    "banque": "Banque Nationale du Canada",
    "institution": "006",
    "transit": "00001",
    "compte": "6200-1234",
}

PAYMENT_METHODS = {
    "carte": {"label": "Carte bancaire", "sub": "Visa, Mastercard, American Express"},
    "virement": {"label": "Virement bancaire", "sub": "Transfert interac ou bancaire"},
    "especes": {"label": "Espèces", "sub": "Remise en main propre (physique)"},
}


# ── Base de données ─────────────────────────────────────────────────────
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ref TEXT UNIQUE NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                apartment TEXT DEFAULT '',
                city TEXT NOT NULL,
                province TEXT NOT NULL,
                postal_code TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                card_last4 TEXT DEFAULT '',
                subtotal REAL NOT NULL,
                shipping REAL NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                product_name TEXT NOT NULL,
                size_label TEXT NOT NULL,
                price REAL NOT NULL,
                qty INTEGER NOT NULL
            );
            """
        )
        # migration : statut administré (anciennes commandes -> 'nouvelle')
        cols = [r[1] for r in db.execute("PRAGMA table_info(orders)").fetchall()]
        if "admin_status" not in cols:
            db.execute(
                "ALTER TABLE orders ADD COLUMN admin_status TEXT NOT NULL DEFAULT 'nouvelle'"
            )


def next_ref():
    with sqlite3.connect(DB_PATH) as db:
        today = datetime.now().strftime("%Y%m%d")
        row = db.execute(
            "SELECT COUNT(*) AS n FROM orders WHERE ref LIKE ?", (f"TP-{today}-%",)
        ).fetchone()
        return f"TP-{today}-{row[0] + 1:04d}"


# ── Helpers panier / totaux ─────────────────────────────────────────────
def cart_items():
    """Retourne les articles du panier (un par format, avec quantité)."""
    items = []
    for key, qty in (session.get("cart", {}) or {}).items():
        size = SIZE_BY_KEY.get(key)
        if size is None or qty <= 0:
            continue
        price = size["price"]
        items.append({
            "key": key,
            "label": size["label"],
            "price": price,
            "qty": qty,
            "subtotal": round(price * qty, 2),
        })
    return items


def cart_count():
    return sum(q for q in session.get("cart", {}).values() if q > 0)


def cart_totals(items):
    subtotal = round(sum(i["subtotal"] for i in items), 2)
    shipping = 0.0 if subtotal >= FREE_SHIPPING_THRESHOLD else SHIPPING_FEE
    if subtotal == 0:
        shipping = 0.0
    return {"subtotal": subtotal, "shipping": round(shipping, 2),
            "total": round(subtotal + shipping, 2)}


@app.context_processor
def inject_globals():
    return {
        "COMPANY": COMPANY,
        "COMPANY_EMAIL": COMPANY_EMAIL,
        "COMPANY_CITY": COMPANY_CITY,
        "SHIPPING_DELAY": SHIPPING_DELAY,
        "SHIPPING_FEE": SHIPPING_FEE,
        "FREE_SHIPPING_THRESHOLD": FREE_SHIPPING_THRESHOLD,
        "PRODUCT_PRICE": PRODUCT_PRICE,
        "PAYMENT_METHODS": PAYMENT_METHODS,
        "cart_count": cart_count(),
    }


@app.template_filter("money")
def money(value):
    return f"{value:,.2f} $".replace(",", "\u202f").replace(".", ",")


# ── Pages ───────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template(
        "index.html",
        notes=NOTES,
        product_name=PRODUCT_NAME,
        product_tagline=PRODUCT_TAGLINE,
        product_desc=PRODUCT_DESC,
        price=PRODUCT_PRICE,
        sizes=PRODUCT_SIZES,
        concentration=CONCENTRATION,
        tenue=TENUE,
        sillage=SILLAGE,
        payment_methods=PAYMENT_METHODS,
        free_threshold=FREE_SHIPPING_THRESHOLD,
    )


@app.route("/panier")
def cart_page():
    items = cart_items()
    totals = cart_totals(items)
    return render_template("panier.html", items=items, totals=totals,
                           product_name=PRODUCT_NAME)


def _cart_key(form):
    """Clé de format valide depuis un formulaire (défaut : premier format)."""
    key = form.get("size") or form.get("key") or PRODUCT_SIZES[0]["key"]
    return key if key in SIZE_BY_KEY else PRODUCT_SIZES[0]["key"]


@app.route("/panier/ajouter", methods=["POST"])
def cart_add():
    try:
        qty = max(1, min(int(request.form.get("qty", 1)), 20))
    except ValueError:
        qty = 1
    key = _cart_key(request.form)
    cart = session.get("cart", {})
    cart[key] = cart.get(key, 0) + qty
    session["cart"] = cart
    return redirect(request.referrer or url_for("index"))


@app.route("/panier/modifier", methods=["POST"])
def cart_update():
    try:
        qty = int(request.form.get("qty", 1))
    except ValueError:
        qty = 1
    key = _cart_key(request.form)
    cart = session.get("cart", {})
    if qty <= 0:
        cart.pop(key, None)
    else:
        cart[key] = min(qty, 20)
    session["cart"] = cart
    return redirect(url_for("cart_page"))


@app.route("/panier/retirer", methods=["POST"])
def cart_remove():
    key = _cart_key(request.form)
    cart = session.get("cart", {})
    cart.pop(key, None)
    session["cart"] = cart
    return redirect(url_for("cart_page"))


@app.route("/commande")
def checkout():
    items = cart_items()
    if not items:
        return redirect(url_for("cart_page"))
    totals = cart_totals(items)
    return render_template(
        "commande.html", items=items, totals=totals,
        product_name=PRODUCT_NAME, payment_methods=PAYMENT_METHODS,
        bank_details=BANK_DETAILS,
    )


POSTAL_RE = re.compile(r"^[A-Za-z]\d[A-Za-z]\s?\d[A-Za-z]\d$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[+()\-.\s\d]{7,20}$")
CARD_RE = re.compile(r"^\d{13,19}$")


def luhn_ok(number):
    digits = [int(d) for d in number if d.isdigit()]
    if len(digits) < 13:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


@app.route("/commande", methods=["POST"])
def checkout_submit():
    items = cart_items()
    if not items:
        return redirect(url_for("cart_page"))
    totals = cart_totals(items)

    f = request.form
    errors = []
    def req(name, label):
        val = (f.get(name) or "").strip()
        if not val:
            errors.append(f"Le champ « {label} » est requis.")
        return val

    first_name = req("first_name", "Prénom")
    last_name = req("last_name", "Nom")
    email = req("email", "Courriel")
    phone = req("phone", "Téléphone")
    address = req("address", "Adresse")
    city = req("city", "Ville")
    province = req("province", "Province")
    postal = req("postal_code", "Code postal")
    apartment = (f.get("apartment") or "").strip()
    method = f.get("payment_method", "")

    if email and not EMAIL_RE.match(email):
        errors.append("Le courriel n'est pas valide.")
    if phone and not PHONE_RE.match(phone):
        errors.append("Le numéro de téléphone n'est pas valide.")
    if postal and not POSTAL_RE.match(postal):
        errors.append("Le code postal doit respecter le format canadien (ex. H2X 1Y4).")

    if method not in PAYMENT_METHODS:
        errors.append("Veuillez choisir une méthode de paiement.")

    card_last4 = ""
    if method == "carte":
        card_name = (f.get("card_name") or "").strip()
        card_number = (f.get("card_number") or "").replace(" ", "").replace("-", "")
        card_expiry = (f.get("card_expiry") or "").strip()
        card_cvc = (f.get("card_cvc") or "").strip()
        if not card_name:
            errors.append("Veuillez indiquer le nom du titulaire de la carte.")
        if not CARD_RE.match(card_number) or not luhn_ok(card_number):
            errors.append("Le numéro de carte est invalide.")
        m = re.match(r"^(\d{2})/(\d{2})$", card_expiry)
        if not m:
            errors.append("La date d'expiration doit être au format MM/AA.")
        else:
            mm, yy = int(m.group(1)), 2000 + int(m.group(2))
            if not (1 <= mm <= 12) or (yy, mm) < (datetime.now().year, datetime.now().month):
                errors.append("La date d'expiration de la carte est dépassée.")
        if not re.match(r"^\d{3,4}$", card_cvc):
            errors.append("Le code de sécurité (CVC) doit contenir 3 ou 4 chiffres.")
        card_last4 = card_number[-4:]

    if errors:
        return render_template(
            "commande.html", items=items, totals=totals,
            product_name=PRODUCT_NAME, payment_methods=PAYMENT_METHODS,
            bank_details=BANK_DETAILS, errors=errors, form=f,
        ), 400

    status = {
        "carte": "Confirmée — paiement reçu",
        "virement": "En attente de réception du virement",
        "especes": "À régler à la remise (espèces)",
    }[method]
    ref = next_ref()
    created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(DB_PATH) as db:
        cur = db.execute(
            """INSERT INTO orders
               (ref, first_name, last_name, email, phone, address, apartment,
                city, province, postal_code, payment_method, card_last4,
                subtotal, shipping, total, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ref, first_name, last_name, email, phone, address, apartment,
             city, province, postal, method, card_last4,
             totals["subtotal"], totals["shipping"], totals["total"], status, created),
        )
        order_id = cur.lastrowid
        for i in items:
            db.execute(
                """INSERT INTO order_items
                   (order_id, product_name, size_label, price, qty)
                   VALUES (?,?,?,?,?)""",
                (order_id, PRODUCT_NAME, i["label"], i["price"], i["qty"]),
            )
    session["cart"] = {}
    return redirect(url_for("confirmation", ref=ref))


@app.route("/confirmation/<ref>")
def confirmation(ref):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE ref = ?", (ref,)).fetchone()
    if order is None:
        return redirect(url_for("index"))
    order_items = db.execute(
        "SELECT * FROM order_items WHERE order_id = ?", (order["id"],)
    ).fetchall()
    bank_details = BANK_DETAILS if order["payment_method"] == "virement" else None
    return render_template(
        "confirmation.html", order=order, order_items=order_items,
        bank_details=bank_details,
        payment_label=PAYMENT_METHODS[order["payment_method"]]["label"],
    )


# ── Administration ──────────────────────────────────────────────
def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("admin"):
        return redirect(url_for("admin_dashboard"))
    error = None
    if request.method == "POST":
        user = (request.form.get("username") or "").strip()
        pwd = request.form.get("password") or ""
        cfg = load_config()
        if user == cfg.get("admin_user") and check_password_hash(cfg.get("admin_password_hash", ""), pwd):
            session["admin"] = True
            nxt = request.args.get("next")
            return redirect(nxt if nxt and nxt.startswith("/") else url_for("admin_dashboard"))
        error = "Identifiants invalides."
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    status_filter = request.args.get("status", "")
    if status_filter not in ADMIN_STATUS:
        status_filter = ""
    rows = db.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    if status_filter:
        rows = [r for r in rows if r["admin_status"] == status_filter]
    counts = {"total": len(db.execute("SELECT id FROM orders").fetchall())}
    for key in ADMIN_STATUS:
        counts[key] = db.execute(
            "SELECT COUNT(*) FROM orders WHERE admin_status = ?", (key,)
        ).fetchone()[0]
    return render_template(
        "admin.html", orders=rows, admin_status=ADMIN_STATUS,
        counts=counts, status_filter=status_filter,
    )


@app.route("/admin/commande/<int:oid>")
@admin_required
def admin_order(oid):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
    if order is None:
        return redirect(url_for("admin_dashboard"))
    items = db.execute(
        "SELECT * FROM order_items WHERE order_id = ?", (oid,)
    ).fetchall()
    return render_template(
        "admin_commande.html", order=order, items=items, admin_status=ADMIN_STATUS,
    )


@app.route("/admin/commande/<int:oid>/statut", methods=["POST"])
@admin_required
def admin_order_status(oid):
    new = request.form.get("status", "")
    if new not in ADMIN_STATUS:
        return redirect(url_for("admin_order", oid=oid))
    db = get_db()
    db.execute("UPDATE orders SET admin_status = ? WHERE id = ?", (new, oid))
    db.commit()
    return redirect(url_for("admin_order", oid=oid))


if __name__ == "__main__":
    init_db()
    app.secret_key = ensure_config()["secret_key"]
    # use_reloader=False : processus unique qui survit en arrière-plan (nohup)
    app.run(host="0.0.0.0", port=PORT, debug=True, use_reloader=False)
