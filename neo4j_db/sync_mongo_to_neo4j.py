"""
Synchronisation REJOUABLE MongoDB -> Neo4j (MERGE, aucun doublon).

Modèle graphe :
  Nœuds (8 labels) : Fournisseur, Port, Entrepot, Plateforme, Client  (tous aussi :Site),
                     Produit, Ville, Categorie
  Relations (7 types) :
    (:Site)-[:ROUTE_VERS {route_id, mode, distance_km, duree_h, cout_eur, co2_kg}]->(:Site)
    (:Fournisseur)-[:FOURNIT]->(:Produit)
    (:Entrepot)-[:STOCKE {quantite, seuil}]->(:Produit)
    (:Client)-[:A_COMMANDE {nb_commandes, quantite}]->(:Produit)
    (:Site)-[:SITUE_A]->(:Ville)
    (:Produit)-[:APPARTIENT_A]->(:Categorie)
    (:Plateforme)-[:DESSERT]->(:Client)
Usage : python neo4j_db/sync_mongo_to_neo4j.py
"""
import sys
from pathlib import Path

from neo4j import GraphDatabase
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import MONGO_DB, MONGO_URI, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER  # noqa: E402

CONSTRAINTS = [
    "CREATE CONSTRAINT site_id IF NOT EXISTS FOR (s:Site) REQUIRE s.site_id IS UNIQUE",
    "CREATE CONSTRAINT produit_sku IF NOT EXISTS FOR (p:Produit) REQUIRE p.sku IS UNIQUE",
    "CREATE CONSTRAINT ville_nom IF NOT EXISTS FOR (v:Ville) REQUIRE v.nom IS UNIQUE",
    "CREATE CONSTRAINT categorie_nom IF NOT EXISTS FOR (c:Categorie) REQUIRE c.nom IS UNIQUE",
    "CREATE CONSTRAINT route_id IF NOT EXISTS FOR ()-[r:ROUTE_VERS]-() REQUIRE r.route_id IS UNIQUE",
    "CREATE INDEX site_type IF NOT EXISTS FOR (s:Site) ON (s.type)",
    "CREATE INDEX route_mode IF NOT EXISTS FOR ()-[r:ROUTE_VERS]-() ON (r.mode)",
]

LABEL = {"ENTREPOT": "Entrepot", "PLATEFORME": "Plateforme", "PORT": "Port"}


def batches(rows, n=500):
    for i in range(0, len(rows), n):
        yield rows[i:i + n]


def run(session, query, rows):
    for b in batches(rows):
        session.run(query, rows=b).consume()


def main():
    db = MongoClient(MONGO_URI)[MONGO_DB]
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    with driver.session() as s:
        for c in CONSTRAINTS:
            s.run(c).consume()

        # --- Sites logistiques (labels dynamiques via 3 requêtes) ---
        sites = list(db.sites.find({}, {"_id": 0, "coord_geo": 0}))
        for t, label in LABEL.items():
            rows = [{"id": x["site_id"], "nom": x["nom"], "ville": x["ville"], "region": x.get("region"),
                     "pays": x["pays"], "lat": x["coord"]["lat"], "lon": x["coord"]["lon"],
                     "capacite": x["capacite_palettes"]} for x in sites if x["type"] == t]
            run(s, f"""UNWIND $rows AS r
                MERGE (n:Site {{site_id: r.id}}) SET n:{label}
                SET n.nom = r.nom, n.type = '{t}', n.ville = r.ville, n.region = r.region, n.pays = r.pays,
                    n.lat = r.lat, n.lon = r.lon, n.capacite = r.capacite
                MERGE (v:Ville {{nom: r.ville}}) SET v.region = r.region, v.pays = r.pays
                MERGE (n)-[:SITUE_A]->(v)""", rows)

        fours = [{"id": f["fournisseur_id"], "nom": f["raison_sociale"], "ville": f["ville"], "region": f.get("region"),
                  "pays": f["pays"], "lat": f["coord"]["lat"], "lon": f["coord"]["lon"], "rse": f["score_rse"],
                  "certifs": f.get("certifications", [])} for f in db.fournisseurs.find()]
        run(s, """UNWIND $rows AS r
            MERGE (n:Site {site_id: r.id}) SET n:Fournisseur
            SET n.nom = r.nom, n.type = 'FOURNISSEUR', n.ville = r.ville, n.pays = r.pays, n.lat = r.lat,
                n.lon = r.lon, n.score_rse = r.rse, n.certifications = r.certifs
            MERGE (v:Ville {nom: r.ville}) SET v.region = r.region, v.pays = r.pays
            MERGE (n)-[:SITUE_A]->(v)""", fours)

        clients = [{"id": c["client_id"], "nom": c["nom"], "segment": c["segment"], "ville": c["ville"],
                    "region": c.get("region"), "pays": c["pays"], "lat": c["coord"]["lat"], "lon": c["coord"]["lon"],
                    "bas_carbone": c.get("preferences", {}).get("livraison_bas_carbone", False)} for c in db.clients.find()]
        run(s, """UNWIND $rows AS r
            MERGE (n:Site {site_id: r.id}) SET n:Client
            SET n.nom = r.nom, n.type = 'CLIENT', n.segment = r.segment, n.ville = r.ville, n.region = r.region,
                n.lat = r.lat, n.lon = r.lon, n.prefere_bas_carbone = r.bas_carbone
            MERGE (v:Ville {nom: r.ville}) SET v.region = r.region, v.pays = r.pays
            MERGE (n)-[:SITUE_A]->(v)""", clients)

        produits = list(db.produits.find({}, {"_id": 0}))
        run(s, """UNWIND $rows AS r
            MERGE (p:Produit {sku: r.sku}) SET p.libelle = r.libelle, p.poids_kg = r.poids_kg,
                p.prix = r.prix_unitaire, p.empreinte = r.empreinte_kgco2e_unite
            MERGE (c:Categorie {nom: r.categorie})
            MERGE (p)-[:APPARTIENT_A]->(c)
            WITH p, r UNWIND r.fournisseurs AS fid
            MATCH (f:Fournisseur {site_id: fid})
            MERGE (f)-[:FOURNIT]->(p)""", produits)

        routes = list(db.routes.find({"actif": True}, {"_id": 0}))
        run(s, """UNWIND $rows AS r
            MATCH (a:Site {site_id: r.origine}), (b:Site {site_id: r.destination})
            MERGE (a)-[e:ROUTE_VERS {route_id: r.route_id}]->(b)
            SET e.mode = r.mode, e.distance_km = r.distance_km, e.duree_h = r.duree_h,
                e.cout_eur = r.cout_eur, e.co2_kg = r.co2_kg""", routes)
        # Relation métier de desserte (dernier kilomètre)
        s.run("""MATCH (p:Plateforme)-[:ROUTE_VERS]->(c:Client) MERGE (p)-[:DESSERT]->(c)""").consume()

        stocks = list(db.stocks.find({}, {"_id": 0, "site_id": 1, "sku": 1, "quantite": 1, "seuil_reappro": 1}))
        run(s, """UNWIND $rows AS r
            MATCH (e:Entrepot {site_id: r.site_id}), (p:Produit {sku: r.sku})
            MERGE (e)-[st:STOCKE]->(p) SET st.quantite = r.quantite, st.seuil = r.seuil_reappro""", stocks)

        demandes = list(db.commandes.aggregate([
            {"$match": {"statut": {"$ne": "ANNULEE"}}}, {"$unwind": "$lignes"},
            {"$group": {"_id": {"c": "$client_id", "p": "$lignes.sku"}, "n": {"$sum": 1}, "q": {"$sum": "$lignes.quantite"}}},
            {"$project": {"_id": 0, "c": "$_id.c", "p": "$_id.p", "n": 1, "q": 1}}]))
        run(s, """UNWIND $rows AS r
            MATCH (c:Client {site_id: r.c}), (p:Produit {sku: r.p})
            MERGE (c)-[a:A_COMMANDE]->(p) SET a.nb_commandes = r.n, a.quantite = r.q""", demandes)

        nodes = s.run("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n ORDER BY n DESC").data()
        rels = s.run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n ORDER BY n DESC").data()
        tot_n = s.run("MATCH (n) RETURN count(n) AS n").single()["n"]
        tot_r = s.run("MATCH ()-[r]->() RETURN count(r) AS n").single()["n"]
    driver.close()
    print("Nœuds par label :", {d["l"]: d["n"] for d in nodes})
    print("Relations par type :", {d["t"]: d["n"] for d in rels})
    print(f"TOTAL : {tot_n} nœuds, {tot_r} relations")


if __name__ == "__main__":
    main()
