"""Value bets foot avec OddsPapi : plusieurs bookmakers comparés à Pinnacle.

  python update.py          -> met à jour le site (5 requêtes, 7 la première fois)
  python update.py ligues   -> liste les championnats disponibles
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---------------- RÉGLAGES ----------------
LIGUES = [  # (pays, championnat) : 5 maximum
    ("england", "premier-league"),
    ("spain", "laliga"),
    ("italy", "serie-a"),
    ("germany", "bundesliga"),
    ("france", "ligue-1"),
]
BOOKMAKERS = {  # chaque bookmaker coûte 1 requête par mise à jour
    "1xbet": "1xBet",
    "melbet": "MelBet (agrément LONACI non confirmé)",
    "betway": "Betway (agrément LONACI non confirmé)",
}
REFERENCE = "pinnacle+30"   # référence pour la probabilité réelle
VALUE_MIN = 0.03            # 3 %
VALUE_MAX = 0.20            # au-delà : presque toujours une erreur de données
COTE_MAX = 6.0              # l'estimation est peu fiable sur les grosses cotes
JOURS = 3
# ------------------------------------------

DOSSIER = Path(__file__).resolve().parent
API = "https://api.oddspapi.io/v4"


def cle_api():
    cle = os.environ.get("ODDSPAPI_KEY", "").strip()
    fichier = DOSSIER / "cle.txt"
    if not cle and fichier.exists():
        cle = fichier.read_text(encoding="utf-8-sig").strip()
    if not cle:
        sys.exit("Clé API absente : crée le fichier cle.txt et colle ta clé dedans.")
    return cle


def appel(chemin, **params):
    time.sleep(2)  # l'API refuse les appels trop rapprochés
    params["apiKey"] = cle_api()
    url = f"{API}/{chemin}?{urllib.parse.urlencode(params)}"
    requete = urllib.request.Request(url, headers={"User-Agent": "valuebet/1.0"})
    try:
        with urllib.request.urlopen(requete, timeout=180) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []  # ce bookmaker n'a pas encore de cotes
        sys.exit(f"Erreur API {e.code} sur /{chemin} : {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Connexion impossible : {e.reason}")


def avec_cache(nom, chemin, **params):
    """Les catalogues changent peu : on les garde 30 jours pour économiser le quota."""
    fichier = DOSSIER / f"cache_{nom}.json"
    if fichier.exists():
        contenu = json.loads(fichier.read_text(encoding="utf-8"))
        if time.time() - contenu["date"] < 30 * 86400:
            return contenu["data"]
    data = appel(chemin, **params)
    if data:
        fichier.write_text(json.dumps({"date": time.time(), "data": data}), encoding="utf-8")
    return data


def cotes_actives(book, market_id):
    """{outcomeId: cote} pour un marché ouvert, sinon {}."""
    if not book or book.get("suspended") or book.get("bookmakerIsActive") is False:
        return {}
    marche = book.get("markets", {}).get(market_id)
    if not marche or marche.get("marketActive") is False:
        return {}
    cotes = {}
    for oid, issue in marche.get("outcomes", {}).items():
        p = issue.get("players", {}).get("0")
        if p and p.get("active") is not False and (p.get("price") or 0) > 1:
            cotes[str(oid)] = float(p["price"])
    return cotes


def chercher_values(match, book_ref, book_pari, nom_book, catalogue):
    values = []
    for market_id in book_pari.get("markets", {}):
        info = catalogue.get(str(market_id))
        if not info or info.get("playerProp"):
            continue
        noms = {str(o["outcomeId"]): o["outcomeName"] for o in info.get("outcomes", [])}
        ref = cotes_actives(book_ref, market_id)
        if len(noms) < 2 or set(ref) != set(noms):
            continue  # il faut toutes les issues pour retirer la marge
        total = sum(1 / c for c in ref.values())
        # "Double chance" : deux issues gagnent à la fois, les probabilités font 200 %
        cible = 2 if "double chance" in info["marketName"].lower() else 1
        if not 0.99 * cible <= total <= 1.12 * cible:
            continue
        for oid, cote in cotes_actives(book_pari, market_id).items():
            if oid not in ref:
                continue
            proba = (1 / ref[oid]) * cible / total
            value = cote * proba - 1
            if VALUE_MIN <= value <= VALUE_MAX and cote <= COTE_MAX:
                ligne = info.get("handicap")
                periode = info.get("period") or ""
                values.append({
                    **match,
                    "bookmaker": nom_book,
                    "marche": info["marketName"],
                    "periode": "" if periode in ("fulltime", "result") else periode,
                    "ligne": ligne if ligne not in (None, 0) else "",
                    "choix": noms[oid],
                    "cote": round(cote, 2),
                    "proba": round(proba * 100, 1),
                    "value": round(value * 100, 1),
                    "cote_min": round((1 + VALUE_MIN) / proba, 2),
                })
    return values


def main():
    tournois = avec_cache("tournois", "tournaments", sportId=10)
    if "ligues" in sys.argv:
        for t in sorted(tournois, key=lambda t: (t.get("categorySlug") or "")):
            if t.get("futureFixtures", 0) or t.get("upcomingFixtures", 0):
                print(f'("{t.get("categorySlug")}", "{t.get("tournamentSlug")}"),')
        return

    ids = [str(t["tournamentId"]) for t in tournois
           if (t.get("categorySlug"), t.get("tournamentSlug")) in LIGUES][:5]
    if not ids:
        sys.exit("Aucun championnat reconnu : lance  python update.py ligues")

    catalogue = {str(m["marketId"]): m for m in avec_cache("marches", "markets", sportId=10)}
    maintenant = datetime.now(timezone.utc)
    iso = "%Y-%m-%dT%H:%M:%SZ"
    matchs = {f["fixtureId"]: f for f in appel(
        "fixtures", sportId=10,
        **{"from": maintenant.strftime(iso),
           "to": (maintenant + timedelta(days=JOURS)).strftime(iso)})}

    cotes = {}
    for bookmaker in (REFERENCE, *BOOKMAKERS):
        for m in appel("odds-by-tournaments", tournamentIds=",".join(ids), bookmaker=bookmaker):
            cotes.setdefault(m["fixtureId"], {}).update(m.get("bookmakerOdds") or {})

    values, analyses = [], 0
    for fixture_id, books in cotes.items():
        m = matchs.get(fixture_id)
        if not m or m.get("statusId") != 0 or REFERENCE not in books:
            continue
        analyses += 1
        match = {
            "match": f'{m.get("participant1Name")} - {m.get("participant2Name")}',
            "ligue": m.get("tournamentName", ""),
            "debut": m.get("startTime"),
        }
        for slug, nom_book in BOOKMAKERS.items():
            if slug in books:
                values += chercher_values(match, books[REFERENCE], books[slug], nom_book, catalogue)

    values.sort(key=lambda v: v["value"], reverse=True)
    data = {"maj": maintenant.strftime(iso), "matchs": analyses, "values": values}
    (DOSSIER / "donnees.js").write_text(
        "window.DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"{analyses} matchs analysés, {len(values)} value bets. Ouvre index.html")


if __name__ == "__main__":
    main()