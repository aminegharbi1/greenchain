"""
10 requêtes MongoDB documentées (dont 5 pipelines d'agrégation) + mesure explain avant/après index.
Usage : python mongo/queries.py   -> écrit outputs/mongo_queries.json et outputs/mongo_explain.json
"""
import json
import sys
from datetime import datetime
from pathlib import Path

from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import MONGO_DB, MONGO_URI, OUTPUT_DIR  # noqa: E402


def get_db():
    return MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)[MONGO_DB]


# Chaque requête : (identifiant, objectif métier, fonction)
def q1_commandes_client(db, client_id="CLI-042"):
    """Q1 (find) — Historique des commandes livrées d'un client, les plus récentes d'abord."""
    return list(db.commandes.find({"client_id": client_id, "statut": "LIVREE"},
                                  {"_id": 0, "commande_id": 1, "date_commande": 1, "montant_total": 1})
                .sort("date_commande", -1).limit(10))


def q2_stocks_sous_seuil(db):
    """Q2 (find + $expr) — Lignes de stock sous le seuil de réapprovisionnement."""
    return list(db.stocks.find({"$expr": {"$lt": ["$quantite", "$seuil_reappro"]}},
                               {"_id": 0, "site_id": 1, "sku": 1, "quantite": 1, "seuil_reappro": 1})
                .sort("quantite", 1).limit(15))


def q3_fournisseurs_responsables(db):
    """Q3 (find sur tableau) — Fournisseurs certifiés ISO 14001 avec un score RSE >= 70."""
    return list(db.fournisseurs.find({"certifications": "ISO 14001", "score_rse": {"$gte": 70}},
                                     {"_id": 0, "fournisseur_id": 1, "raison_sociale": 1, "score_rse": 1, "pays": 1})
                .sort("score_rse", -1))


def q4_routes_bas_carbone(db):
    """Q4 (find) — Tronçons ferroviaires ou fluviaux de plus de 200 km (alternatives bas carbone)."""
    return list(db.routes.find({"mode": {"$in": ["RAIL", "FLUVIAL"]}, "distance_km": {"$gt": 200}},
                               {"_id": 0, "route_id": 1, "origine": 1, "destination": 1, "mode": 1,
                                "distance_km": 1, "co2_kg": 1}).sort("co2_kg", 1).limit(10))


def q5_sites_proches(db, lon=4.836, lat=45.764, km=60):
    """Q5 (géospatiale $near) — Sites logistiques à moins de 60 km de Lyon."""
    return list(db.sites.find({"coord_geo": {"$near": {"$geometry": {"type": "Point", "coordinates": [lon, lat]},
                                                        "$maxDistance": km * 1000}}},
                              {"_id": 0, "site_id": 1, "type": 1, "ville": 1}))


def p1_ca_mensuel_categorie(db):
    """P1 (agrégation $unwind/$lookup/$group) — Chiffre d'affaires mensuel par catégorie de produit."""
    return list(db.commandes.aggregate([
        {"$match": {"statut": {"$ne": "ANNULEE"}}},
        {"$unwind": "$lignes"},
        {"$lookup": {"from": "produits", "localField": "lignes.sku", "foreignField": "sku", "as": "p"}},
        {"$unwind": "$p"},
        {"$group": {"_id": {"mois": {"$dateToString": {"format": "%Y-%m", "date": "$date_commande"}},
                            "categorie": "$p.categorie"},
                    "ca": {"$sum": "$lignes.montant"}, "unites": {"$sum": "$lignes.quantite"}}},
        {"$sort": {"_id.mois": 1, "ca": -1}},
        {"$project": {"_id": 0, "mois": "$_id.mois", "categorie": "$_id.categorie", "ca": {"$round": ["$ca", 0]},
                      "unites": 1}},
    ]))


def p2_co2_par_region(db):
    """P2 (agrégation $lookup clients) — CO2 estimé et taux de ponctualité par région de livraison."""
    return list(db.commandes.aggregate([
        {"$lookup": {"from": "clients", "localField": "client_id", "foreignField": "client_id", "as": "c"}},
        {"$unwind": "$c"},
        {"$group": {"_id": "$c.region", "commandes": {"$sum": 1},
                    "co2_kg": {"$sum": "$transport.co2_estime_kg"},
                    "livrees": {"$sum": {"$cond": [{"$eq": ["$statut", "LIVREE"]}, 1, 0]}},
                    "a_l_heure": {"$sum": {"$cond": [{"$eq": ["$livraison.a_l_heure", True]}, 1, 0]}}}},
        {"$project": {"_id": 0, "region": "$_id", "commandes": 1, "co2_kg": {"$round": ["$co2_kg", 1]},
                      "taux_ponctualite": {"$cond": [{"$gt": ["$livrees", 0]},
                                                     {"$round": [{"$multiply": [{"$divide": ["$a_l_heure", "$livrees"]}, 100]}, 1]},
                                                     None]}}},
        {"$sort": {"co2_kg": -1}},
    ]))


def p3_tableau_de_bord_facet(db):
    """P3 (agrégation $facet) — Indicateurs du tableau de bord en une seule passe."""
    return list(db.commandes.aggregate([
        {"$facet": {
            "par_statut": [{"$group": {"_id": "$statut", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}],
            "par_mode": [{"$group": {"_id": "$transport.mode_principal", "n": {"$sum": 1},
                                     "co2": {"$sum": "$transport.co2_estime_kg"}}}],
            "tranches_montant": [{"$bucket": {"groupBy": "$montant_total", "boundaries": [0, 1000, 5000, 15000, 50000, 1e9],
                                              "default": "autre", "output": {"n": {"$sum": 1}}}}],
            "top_produits": [{"$unwind": "$lignes"}, {"$group": {"_id": "$lignes.libelle", "qte": {"$sum": "$lignes.quantite"}}},
                             {"$sort": {"qte": -1}}, {"$limit": 5}],
            "incidents": [{"$match": {"incident": {"$exists": True}}}, {"$group": {"_id": "$incident.type", "n": {"$sum": 1}}}],
        }}
    ]))


def p4_couverture_stock(db):
    """P4 (agrégation $lookup inverse) — Couverture du stock : stock total vs demande totale par produit."""
    return list(db.produits.aggregate([
        {"$lookup": {"from": "stocks", "localField": "sku", "foreignField": "sku", "as": "st"}},
        {"$lookup": {"from": "commandes", "let": {"s": "$sku"}, "as": "dem",
                     "pipeline": [{"$unwind": "$lignes"}, {"$match": {"$expr": {"$eq": ["$lignes.sku", "$$s"]}}},
                                  {"$group": {"_id": None, "q": {"$sum": "$lignes.quantite"}}}]}},
        {"$project": {"_id": 0, "sku": 1, "libelle": 1, "stock": {"$sum": "$st.quantite"},
                      "demande": {"$ifNull": [{"$first": "$dem.q"}, 0]}, "nb_fournisseurs": {"$size": "$fournisseurs"}}},
        {"$addFields": {"ratio_couverture": {"$cond": [{"$gt": ["$demande", 0]},
                                                       {"$round": [{"$divide": ["$stock", "$demande"]}, 2]}, None]}}},
        {"$sort": {"ratio_couverture": 1}}, {"$limit": 10},
    ]))


def p5_fournisseurs_mono_source(db):
    """P5 (agrégation $unwind/$group/$lookup) — Produits à source unique et RSE du fournisseur (risque)."""
    return list(db.produits.aggregate([
        {"$match": {"fournisseurs": {"$size": 1}}},
        {"$unwind": "$fournisseurs"},
        {"$lookup": {"from": "fournisseurs", "localField": "fournisseurs", "foreignField": "fournisseur_id", "as": "f"}},
        {"$unwind": "$f"},
        {"$group": {"_id": "$f.fournisseur_id", "pays": {"$first": "$f.pays"}, "score_rse": {"$first": "$f.score_rse"},
                    "produits_dependants": {"$push": "$sku"}, "n": {"$sum": 1}}},
        {"$sort": {"n": -1, "score_rse": 1}}, {"$limit": 10},
    ]))


QUERIES = [q1_commandes_client, q2_stocks_sous_seuil, q3_fournisseurs_responsables, q4_routes_bas_carbone,
           q5_sites_proches, p1_ca_mensuel_categorie, p2_co2_par_region, p3_tableau_de_bord_facet,
           p4_couverture_stock, p5_fournisseurs_mono_source]


def explain_before_after(db):
    """Mesure explain('executionStats') de Q1 sans puis avec l'index composé ix_client_statut_date."""
    filt = {"client_id": "CLI-042", "statut": "LIVREE"}

    def stats():
        cur = db.commandes.find(filt).sort("date_commande", -1)
        ex = cur.explain()
        es = ex["executionStats"]
        plan = ex["queryPlanner"]["winningPlan"]

        def stages(p):
            out = [p.get("stage")]
            for k in ("inputStage",):
                if k in p:
                    out += stages(p[k])
            return out
        return {"plan": " <- ".join(filter(None, stages(plan.get("queryPlan", plan)))),
                "docsExamined": es["totalDocsExamined"], "keysExamined": es["totalKeysExamined"],
                "nReturned": es["nReturned"], "ms": es["executionTimeMillis"]}

    db.commandes.drop_index("ix_client_statut_date")
    avant = stats()
    db.commandes.create_index([("client_id", 1), ("statut", 1), ("date_commande", -1)], name="ix_client_statut_date")
    apres = stats()
    return {"requete": "commandes.find({client_id:'CLI-042', statut:'LIVREE'}).sort({date_commande:-1})",
            "avant_index": avant, "apres_index": apres}


def _jsonable(o):
    if isinstance(o, datetime):
        return o.isoformat()
    return str(o)


def main():
    db = get_db()
    out = []
    for fn in QUERIES:
        t0 = datetime.now()
        res = fn(db)
        ms = (datetime.now() - t0).total_seconds() * 1000
        out.append({"id": fn.__name__, "description": fn.__doc__.strip(), "nb_resultats": len(res),
                    "duree_ms": round(ms, 1), "extrait": res[:5]})
        print(f"{fn.__name__:32s} {len(res):4d} résultats  {ms:7.1f} ms")
    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / "mongo_queries.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=_jsonable), encoding="utf-8")
    ex = explain_before_after(db)
    (OUTPUT_DIR / "mongo_explain.json").write_text(json.dumps(ex, ensure_ascii=False, indent=1), encoding="utf-8")
    print("explain avant :", ex["avant_index"])
    print("explain après :", ex["apres_index"])


if __name__ == "__main__":
    main()
