#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit E2E TeryParfum — parcours boutique complet (desktop + mobile).
Formats : 100 ml → 37 $ / 50 ml → 19 $ / 30 ml → 12 $. Livraison 9,95 $,
offerte dès 150 $. Tenue : 6 heures. Extrait de parfum « pour la sortie ».
Usage : python3 check_teryparfum.py"""
import os
import sqlite3
import time
import uuid

from playwright.sync_api import sync_playwright

BASE = "/mnt/c/Users/Robii/Videos/teryparfum"
DB = os.path.join(BASE, "tery.db")
URL = "http://127.0.0.1:8790"
SHOT = os.path.join(BASE, "audit2")
os.makedirs(SHOT, exist_ok=True)

EMAIL = f"test-tery-{uuid.uuid4().hex[:8]}@example.com"
PASS_LINES, FAIL_LINES = [], []
BASE_ORDERS = 0


def check(name, ok, detail=""):
    (PASS_LINES if ok else FAIL_LINES).append(f"{name}: {detail if not ok else 'OK'}")
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if not ok else ""))


def db_orders():
    with sqlite3.connect(DB) as c:
        return c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]


def goto(page, url, wait_until="domcontentloaded"):
    """goto avec 3 tentatives — l'environnement WSL/drvfs fige parfois Chromium."""
    last = None
    for attempt in range(3):
        try:
            page.goto(url, wait_until=wait_until)
            return
        except Exception as e:  # noqa: BLE001 — on réessaie, puis on remonte
            last = e
            page.wait_for_timeout(2500)
    raise last


def wait_cart_count(page, expected):
    """Poll jusqu'à 5 s : le compteur panier atteint la valeur attendue."""
    for _ in range(20):
        if page.locator(".cart-count").inner_text().strip() == expected:
            return True
        page.wait_for_timeout(250)
    return False


def main():
    global BASE_ORDERS
    BASE_ORDERS = db_orders()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path="/snap/bin/chromium")

        # ═══════════ DESKTOP 1440x900 ═══════════
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.set_default_timeout(60000)  # drvfs lent : premier chargement > 30 s
        errs = []
        page.on("pageerror", lambda e: errs.append("PAGEERROR: " + str(e)))
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)

        # Accueil
        goto(page, URL, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        body = page.inner_text("body")
        check("accueil: titre", "TeryParfum" in page.title() and "Extrait de Parfum" in page.title())
        check("accueil: prix 100 ml 37,00 CAD", "37,00" in body and "CAD" in body)
        check("accueil: 3 formats présents",
              all(x in body for x in ["100 ml", "50 ml", "30 ml", "19,00", "12,00"]))
        check("accueil: tagline sortie", "magnifique pour la sortie" in body)
        check("accueil: description extérieur/sortie",
              all(x in body for x in ["mariages", "boîtes de nuit", "extérieur"]))
        check("accueil: tenue visible", "6 heures" in body and "Longue tenue" in body)
        check("accueil: 3 niveaux de notes",
              all(x in body for x in ["Notes de tête", "Notes de cœur", "Notes de fond"]))
        check("accueil: lavande au cœur", "Lavande de Provence" in body)
        check("accueil: livraison 24-48h Québec", "Livraison 24 à 48 h partout au Québec" in body)
        check("accueil: 3 paiements",
              all(x in body for x in ["Carte bancaire", "Virement bancaire", "Espèces"]))
        check("accueil: images chargées",
              page.evaluate("[...document.images].every(i => i.complete && i.naturalWidth > 0)"))
        overflow = page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        check("accueil: pas de débordement horizontal", overflow)
        main_src = page.locator("#galleryMain").get_attribute("src") or ""
        check("accueil: hero photo réelle",
              any(main_src.endswith(f"tp{i}.webp") for i in range(5)), main_src)
        check("accueil: galerie 5 miniatures", page.locator(".gallery-thumb").count() == 5)
        page.locator(".gallery-thumb[data-full$='tp4.webp']").click()
        page.wait_for_timeout(400)
        check("galerie: clic change l'image principale",
              (page.locator("#galleryMain").get_attribute("src") or "").endswith("tp4.webp"))

        # Sélecteur de format : 3 radios, 100 ml coché par défaut
        check("produit: 3 options de format", page.locator(".buy-size .size-option").count() == 3)
        check("produit: 100 ml coché par défaut",
              page.locator(".buy-size input[name=size]:checked").input_value() == "100")

        # Stepper quantité page produit : ajuste sans soumettre
        page.locator(".buy-qty .qty-btn[data-step='1']").click()
        page.wait_for_timeout(300)
        check("produit: stepper quantité = 2",
              page.locator(".buy-qty .qty-input").input_value() == "2")
        check("produit: stepper ne soumet pas",
              page.locator(".cart-count").inner_text().strip() == "")

        # Prix dynamique selon le format (JS) — quantité ramenée à 1 pour
        # vérifier le prix unitaire de chaque format
        page.fill(".buy-qty .qty-input", "1")
        page.locator(".buy-size input[value='30']").check(force=True)
        page.wait_for_timeout(300)
        check("produit: prix 30 ml = 12,00",
              "12,00" in page.locator(".buy-price-value").inner_text())
        page.locator(".buy-size input[value='50']").check(force=True)
        page.wait_for_timeout(300)
        check("produit: prix 50 ml = 19,00",
              "19,00" in page.locator(".buy-price-value").inner_text())
        page.locator(".buy-size input[value='100']").check(force=True)
        page.wait_for_timeout(300)
        check("produit: retour 100 ml = 37,00",
              "37,00" in page.locator(".buy-price-value").inner_text())

        # Ajout : 100 ml ×2 → compteur 2 ; puis 50 ml ×1 → compteur 3
        page.fill(".buy-qty .qty-input", "2")
        page.locator(".js-add-cart button[type=submit]").click()
        check("ajout: compteur = 2 (qty honorée)",
              wait_cart_count(page, "2"))
        page.locator(".buy-size input[value='50']").check(force=True)
        page.fill(".buy-qty .qty-input", "1")
        page.locator(".js-add-cart button[type=submit]").click()
        check("ajout: compteur = 3", wait_cart_count(page, "3"))
        page.screenshot(path=os.path.join(SHOT, "01-hero.png"))

        # Panier : 2 lignes (100 ml ×2 = 74,00 ; 50 ml ×1 = 19,00) → 93,00 + 9,95 = 102,95
        goto(page, URL + "/panier", wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        check("panier: 2 articles", page.locator(".cart-row").count() == 2)
        check("panier: ligne 1 = 100 ml ×2",
              "100 ml" in page.locator(".cart-row").nth(0).inner_text()
              and page.locator(".cart-row").nth(0).locator(".qty-input").input_value() == "2")
        check("panier: ligne 2 = 50 ml ×1",
              "50 ml" in page.locator(".cart-row").nth(1).inner_text()
              and page.locator(".cart-row").nth(1).locator(".qty-input").input_value() == "1")
        tot3 = page.inner_text(".cart-summary")
        html = page.content()
        check("panier: total 102,95 (livraison 9,95)",
              "102,95" in tot3 and "9,95" in tot3 and 'free">Offerte' not in html)
        # 100 ml ×4 + 50 ml = 167,00 → livraison offerte
        page.locator(".cart-row").nth(0).locator(".qty-btn[data-step='1']").click()
        page.wait_for_timeout(1200)
        page.locator(".cart-row").nth(0).locator(".qty-btn[data-step='1']").click()
        page.wait_for_timeout(1200)
        html4 = page.content()
        tot4 = page.inner_text(".cart-summary")
        check("panier: qty 4 → livraison offerte, total 167,00",
              page.locator(".cart-row").nth(0).locator(".qty-input").input_value() == "4"
              and "167,00" in tot4 and 'free">Offerte' in html4)
        page.screenshot(path=os.path.join(SHOT, "02-panier.png"))

        # Commande — virement
        goto(page, URL + "/commande", wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        check("commande: recap 2 lignes", page.locator(".summary-item").count() == 2)
        rec = page.inner_text(".checkout-summary")
        check("commande: formats dans le récap",
              "100 ml" in rec and "50 ml" in rec and "167,00" in rec)
        check("commande: carte active par défaut",
              page.locator("#panel-carte").evaluate("el => el.classList.contains('active')"))
        page.locator("input[name='payment_method'][value='virement']").check(force=True)
        page.wait_for_timeout(400)
        check("commande: panneau virement visible",
              page.locator("#panel-virement").evaluate("el => el.classList.contains('active')"))
        check("commande: carte non requise si virement",
              not page.locator("#card_number").evaluate("el => el.required"))
        bank = page.inner_text("#panel-virement")
        check("commande: coordonnées bancaires", "Banque Nationale" in bank and "6200-1234" in bank)

        page.fill("#first_name", "Test")
        page.fill("#last_name", "Tery")
        page.fill("#email", EMAIL)
        page.fill("#phone", "514 555-0199")
        page.fill("#address", "1234, rue de la Montagne")
        page.fill("#city", "Montréal")
        page.fill("#postal_code", "H2X 1Y4")
        page.click("button[type=submit]")
        page.wait_for_url("**/confirmation/TP-*", timeout=15000)
        page.wait_for_timeout(1500)
        conf = page.inner_text("body")
        ref = page.url.split("/")[-1]
        check("confirmation: merci + prénom", "Merci, Test" in conf)
        check("confirmation: statut virement", "En attente de votre virement" in conf)
        check("confirmation: référence affichée", ref in conf)
        check("confirmation: coordonnées bancaires", "Banque Nationale" in conf)
        check("confirmation: livraison 24-48h", "24 à 48 h partout au Québec" in conf)
        check("confirmation: formats + total 167,00",
              "100 ml" in conf and "50 ml" in conf and "167,00" in conf.replace("\u202f", " "))
        page.screenshot(path=os.path.join(SHOT, "03-confirmation-virement.png"))

        # ── Administration ──
        goto(page, URL + "/admin", wait_until="domcontentloaded")
        page.wait_for_timeout(1000)
        check("admin: accès protégé (redirect login)", "/admin/login" in page.url, page.url)
        page.fill("#username", "admin")
        page.fill("#password", "mauvais")
        page.click("button[type=submit]")
        page.wait_for_timeout(800)
        check("admin: mauvais mot de passe rejeté",
              "Identifiants invalides" in page.inner_text("body"))
        page.fill("#password", "admin123")
        page.click("button[type=submit]")
        page.wait_for_url("**/admin", timeout=10000)
        page.wait_for_timeout(800)
        check("admin: commande listée", ref in page.inner_text("body"))
        page.click("a[href^='/admin/commande/']")
        page.wait_for_timeout(1000)
        detail = page.inner_text("body")
        check("admin: détail commande",
              ref in detail and "Virement bancaire" in detail
              and "Montréal" in detail and "167,00" in detail.replace("\u202f", " "))
        check("admin: articles du détail",
              "4 ×" in detail and "100 ml" in detail and "50 ml" in detail)
        page.select_option("select[name=status]", "expediee")
        page.click(".status-form button[type=submit]")
        page.wait_for_timeout(1000)
        check("admin: statut mis à jour", "Expédiée" in page.inner_text("body"))
        with sqlite3.connect(DB) as c:
            st = c.execute("SELECT admin_status FROM orders WHERE ref = ?", (ref,)).fetchone()
        check("admin: statut en BDD", st is not None and st[0] == "expediee", str(st))
        goto(page, URL + "/admin/logout", wait_until="domcontentloaded")
        page.wait_for_timeout(600)
        check("admin: déconnexion", page.url.endswith("/admin/login"))
        page.screenshot(path=os.path.join(SHOT, "08-admin.png"))

        # Validation serveur : code postal invalide
        goto(page, URL, wait_until="domcontentloaded")
        page.wait_for_timeout(800)
        page.locator(".js-add-cart button[type=submit]").click()
        page.wait_for_timeout(900)
        goto(page, URL + "/commande", wait_until="domcontentloaded")
        page.wait_for_timeout(1000)
        page.fill("#first_name", "Test")
        page.fill("#last_name", "Tery")
        page.fill("#email", EMAIL)
        page.fill("#phone", "514 555-0199")
        page.fill("#address", "1234, rue de la Montagne")
        page.fill("#city", "Montréal")
        page.fill("#postal_code", "ABC1234")
        page.locator("input[name='payment_method'][value='virement']").check(force=True)
        page.wait_for_timeout(300)
        page.click("button[type=submit]")
        page.wait_for_timeout(1500)
        page.wait_for_url("**/commande", timeout=5000)
        page.wait_for_timeout(600)
        check("validation: code postal rejeté",
              "code postal" in page.inner_text(".flash-error").lower())
        check("validation: champs conservés",
              page.input_value("#postal_code") == "ABC1234")

        # Carte bancaire (Luhn 4242...)
        page.fill("#postal_code", "H2X 1Y4")
        page.locator("input[name='payment_method'][value='carte']").check(force=True)
        page.wait_for_timeout(300)
        check("validation: carte requise si sélectionnée",
              page.locator("#card_number").evaluate("el => el.required"))
        page.fill("#card_name", "Test Tery")
        page.fill("#card_number", "4242424242424242")
        page.fill("#card_expiry", "12/30")
        page.fill("#card_cvc", "123")
        page.click("button[type=submit]")
        page.wait_for_url("**/confirmation/TP-*", timeout=15000)
        page.wait_for_timeout(1500)
        conf2 = page.inner_text("body")
        check("confirmation: paiement carte accepté",
              "Paiement accepté" in conf2 and "4242" in conf2)
        page.screenshot(path=os.path.join(SHOT, "04-confirmation-carte.png"))

        # Espèces
        goto(page, URL, wait_until="domcontentloaded")
        page.wait_for_timeout(800)
        page.locator(".js-add-cart button[type=submit]").click()
        page.wait_for_timeout(900)
        goto(page, URL + "/commande", wait_until="domcontentloaded")
        page.wait_for_timeout(1000)
        page.fill("#first_name", "Test")
        page.fill("#last_name", "Tery")
        page.fill("#email", EMAIL)
        page.fill("#phone", "514 555-0199")
        page.fill("#address", "1234, rue de la Montagne")
        page.fill("#city", "Montréal")
        page.fill("#postal_code", "H2X 1Y4")
        page.locator("input[name='payment_method'][value='especes']").check(force=True)
        page.wait_for_timeout(300)
        page.click("button[type=submit]")
        page.wait_for_url("**/confirmation/TP-*", timeout=15000)
        page.wait_for_timeout(1500)
        conf3 = page.inner_text("body")
        check("confirmation: espèces à la remise",
              "espèces" in conf3.lower() and "remise" in conf3.lower())
        page.screenshot(path=os.path.join(SHOT, "05-confirmation-especes.png"))

        check("aucune erreur JS/console desktop", len(errs) == 0, "; ".join(errs[:4]))
        ctx.close()

        # ═══════════ MOBILE 390x844 ═══════════
        ctx2 = browser.new_context(viewport={"width": 390, "height": 844})
        page2 = ctx2.new_page()
        page2.set_default_timeout(60000)
        errs2 = []
        page2.on("pageerror", lambda e: errs2.append("PAGEERROR: " + str(e)))
        page2.on("console", lambda m: errs2.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        goto(page2, URL, wait_until="domcontentloaded")
        page2.wait_for_timeout(2000)
        ov = page2.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        check("mobile: pas de débordement horizontal", ov)
        nav_display = page2.locator(".nav").evaluate("el => getComputedStyle(el).display")
        check("mobile: nav repliée", nav_display == "none")
        check("mobile: images chargées",
              page2.evaluate("[...document.images].every(i => i.complete && i.naturalWidth > 0)"))
        check("mobile: prix 100 ml visible", "37,00" in page2.inner_text("body"))
        check("mobile: formats visibles",
              all(x in page2.inner_text("body") for x in ["100 ml", "50 ml", "30 ml"]))
        page2.screenshot(path=os.path.join(SHOT, "06-mobile-hero.png"))
        page2.locator(".js-add-cart button[type=submit]").click()
        page2.wait_for_timeout(900)
        goto(page2, URL + "/panier", wait_until="domcontentloaded")
        page2.wait_for_timeout(1000)
        check("mobile: panier 1 article", page2.locator(".cart-row").count() == 1)
        goto(page2, URL + "/commande", wait_until="domcontentloaded")
        page2.wait_for_timeout(1000)
        ov2 = page2.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        check("mobile: checkout sans débordement", ov2)
        page2.screenshot(path=os.path.join(SHOT, "07-mobile-checkout.png"))
        check("aucune erreur JS/console mobile", len(errs2) == 0, "; ".join(errs2[:4]))
        ctx2.close()
        browser.close()

    # BDD : 3 commandes de test créées
    n = db_orders()
    check("bdd: 3 commandes créées", n == BASE_ORDERS + 3, f"base={BASE_ORDERS} apres={n}")
    with sqlite3.connect(DB) as c:
        row = c.execute(
            "SELECT payment_method, card_last4, subtotal, shipping, total, status "
            "FROM orders WHERE email = ? ORDER BY id LIMIT 1", (EMAIL,)).fetchone()
        check("bdd: méthode + totaux persistés",
              row is not None and row[0] == "virement" and row[4] == 167.0, str(row))
        items = c.execute(
            "SELECT COUNT(*) FROM order_items oi JOIN orders o ON oi.order_id=o.id "
            "WHERE o.email = ?", (EMAIL,)).fetchone()[0]
        check("bdd: articles persistés (≥3)", items >= 3, f"items={items}")
        labels = [r[0] for r in c.execute(
            "SELECT DISTINCT oi.size_label FROM order_items oi "
            "JOIN orders o ON oi.order_id=o.id WHERE o.email = ?", (EMAIL,))]
        check("bdd: formats persistés (100 ml + 50 ml)",
              "100 ml" in labels and "50 ml" in labels, str(labels))

    # ── Nettoyage des commandes de test ──
    with sqlite3.connect(DB) as c:
        c.execute("DELETE FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE email = ?)", (EMAIL,))
        c.execute("DELETE FROM orders WHERE email = ?", (EMAIL,))
    check("bdd: nettoyage effectué", db_orders() == BASE_ORDERS, f"apres={db_orders()}")

    print("\n═══════════════════════════════════════")
    print(f"PASS: {len(PASS_LINES)}   FAIL: {len(FAIL_LINES)}")
    if FAIL_LINES:
        print("ÉCHECS:")
        for f in FAIL_LINES:
            print("  - " + f)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
