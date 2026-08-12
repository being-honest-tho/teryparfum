/* TERYPARFUM — interactions boutique */
(function () {
  "use strict";

  /* ── Ajout au panier en AJAX (dégradation : POST classique) ── */
  document.querySelectorAll("form.js-add-cart").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var btn = form.querySelector("button[type=submit]");
      var original = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Ajouté ✓";
      fetch(form.action, { method: "POST", body: new FormData(form) })
        .then(function (res) {
          if (!res.ok) throw new Error("http " + res.status);
          bumpCart(parseInt((form.querySelector(".qty-input") || {}).value, 10) || 1);
          setTimeout(function () {
            btn.disabled = false;
            btn.textContent = original;
          }, 1400);
        })
        .catch(function () {
          // repli : soumission classique (navigation complète)
          btn.disabled = false;
          btn.textContent = original;
          form.submit();
        });
    });
  });

  function bumpCart(qty) {
    var el = document.querySelector(".cart-count");
    if (!el) return;
    var n = parseInt(el.textContent, 10) || 0;
    el.textContent = n + (qty || 1);
    el.classList.remove("bump");
    void el.offsetWidth;
    el.classList.add("bump");
  }

  /* ── Steppers de quantité (page produit : ajuste, panier : soumet) ── */
  document.querySelectorAll(".qty-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var form = btn.closest("form");
      if (!form) return;
      var input = form.querySelector(".qty-input");
      var step = parseInt(btn.dataset.step, 10);
      var qty = Math.min(20, Math.max(1, (parseInt(input.value, 10) || 1) + step));
      input.value = qty;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      if (form.classList.contains("qty-form")) form.submit();
    });
  });

  /* ── Méthodes de paiement (commande) ── */
  var CARD_FIELDS = ["card_name", "card_number", "card_expiry", "card_cvc"];

  function togglePanels() {
    var checked = document.querySelector('input[name="payment_method"]:checked');
    if (!checked) return;
    ["carte", "virement", "especes"].forEach(function (key) {
      var panel = document.getElementById("panel-" + key);
      if (panel) panel.classList.toggle("active", key === checked.value);
    });
    CARD_FIELDS.forEach(function (name) {
      var input = document.getElementById(name);
      if (input) input.required = (checked.value === "carte");
    });
  }

  document.querySelectorAll('input[name="payment_method"]').forEach(function (radio) {
    radio.addEventListener("change", togglePanels);
  });
  togglePanels();

  /* ── Formatage carte bancaire ── */
  var cardNumber = document.getElementById("card_number");
  if (cardNumber) {
    cardNumber.addEventListener("input", function () {
      var digits = this.value.replace(/\D/g, "").slice(0, 19);
      this.value = digits.replace(/(.{4})/g, "$1 ").trim();
    });
  }
  var cardExpiry = document.getElementById("card_expiry");
  if (cardExpiry) {
    cardExpiry.addEventListener("input", function () {
      var digits = this.value.replace(/\D/g, "").slice(0, 4);
      this.value = digits.length > 2 ? digits.slice(0, 2) + "/" + digits.slice(2) : digits;
    });
  }
  var cardCvc = document.getElementById("card_cvc");
  if (cardCvc) {
    cardCvc.addEventListener("input", function () {
      this.value = this.value.replace(/\D/g, "").slice(0, 4);
    });
  }

  /* ── Galerie produit (miniatures — clic manuel uniquement) ── */
  var galleryMain = document.getElementById("galleryMain");
  var galleryThumbs = Array.prototype.slice.call(document.querySelectorAll(".gallery-thumb"));

  function showThumb(thumb) {
    if (!galleryMain || !thumb) return;
    galleryMain.src = thumb.dataset.full;
    galleryMain.alt = thumb.dataset.alt || galleryMain.alt;
    galleryThumbs.forEach(function (t) {
      t.classList.toggle("active", t === thumb);
    });
  }

  galleryThumbs.forEach(function (thumb) {
    thumb.addEventListener("click", function () {
      showThumb(thumb);
    });
  });

  /* ── Prix selon le format et la quantité ── */
  var priceValue = document.querySelector(".buy-price-value");
  var priceNote = document.querySelector(".buy-price-note");
  var buyQty = document.querySelector(".buy-qty .qty-input");
  var sizeRadios = Array.prototype.slice.call(
    document.querySelectorAll(".buy-size input[name='size']")
  );

  if (priceValue && buyQty) {
    var fmt = function (n) { return n.toFixed(2).replace(".", ","); };
    function currentSize() {
      return document.querySelector(".buy-size input[name='size']:checked")
        || sizeRadios[0];
    }
    function updatePrice() {
      var size = currentSize();
      var unit = parseFloat((size && size.dataset.price) || priceValue.dataset.unit || "0") || 0;
      var q = Math.min(20, Math.max(1, parseInt(buyQty.value, 10) || 1));
      priceValue.innerHTML = fmt(unit * q) + " $ <small>CAD</small>";
      if (priceNote) {
        priceNote.textContent = q > 1
          ? q + " × " + fmt(unit) + " $" + (size ? " · " + size.dataset.label : "")
          : (size ? size.dataset.label + " — " : "") + "Extrait de parfum — 30 % de concentration";
      }
    }
    buyQty.addEventListener("input", updatePrice);
    buyQty.addEventListener("change", updatePrice);
    sizeRadios.forEach(function (r) { r.addEventListener("change", updatePrice); });
    updatePrice();
  }
})();
