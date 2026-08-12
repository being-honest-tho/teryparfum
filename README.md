# TeryParfum — Boutique d'extrait de parfum

Boutique en ligne (Flask) de TeryParfum : **extrait de parfum pour la sortie** —
soirées gala, mariages, événements et boîtes de nuit. Tenue **6 heures**.

![Aperçu de la boutique](preview.png)

**Aperçu en ligne (vitrine statique) :** <https://being-honest-tho.github.io/teryparfum/>

## Formats & prix

| Format | Prix |
|--------|------|
| 100 ml | 37 $ |
| 50 ml  | 19 $ |
| 30 ml  | 12 $ |

Livraison 24 à 48 h partout au Québec (9,95 $, offerte dès 150 $).
Paiement : carte bancaire, virement, espèces.

## Lancer localement

```bash
cd teryparfum
/usr/bin/python3 app.py   # http://127.0.0.1:8790
```

Le premier lancement crée `tery.db` et `config.json` automatiquement
(compte admin par défaut : `admin` / `admin123`).

## Tests

```bash
python3 check_teryparfum.py
```

Audit E2E Playwright : 68 vérifications, desktop + mobile (parcours panier,
commande, confirmation, admin, base de données).
