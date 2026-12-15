"""
12 requêtes Cypher documentées (parcours de longueur variable, motifs complexes, OPTIONAL MATCH,
WITH, WHERE, UNWIND, COLLECT, agrégations) + PROFILE avant/après index.
Usage : python neo4j_db/queries.py -> outputs/cypher_queries.json, outputs/neo4j_profile.json
"""
import json
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER, OUTPUT_DIR  # noqa: E402

QUERIES = [
    ("C1", "Parcours de longueur variable : nombre de clients atteignables depuis un fournisseur en 6 sauts maximum",
     """MATCH (f:Fournisseur {site_id: $fournisseur})
        MATCH (f)-[:ROUTE_VERS*1..6]->(c:Client)
        RETURN f.nom AS fournisseur, count(DISTINCT c) AS clients_atteignables""",
     {"fournisseur": "FOU-001"}),
    ("C2", "Plus court chemin en nombre de sauts (shortestPath) entre un fournisseur et un client",
     """MATCH (f:Fournisseur {site_id: $f}), (c:Client {site_id: $c})
        MATCH p = shortestPath((f)-[:ROUTE_VERS*..10]->(c))
        RETURN [n IN nodes(p) | n.site_id] AS etapes, length(p) AS sauts,
               reduce(t = 0.0, r IN relationships(p) | t + r.duree_h) AS duree_h,
               reduce(t = 0.0, r IN relationships(p) | t + r.co2_kg) AS co2_kg""",
     {"f": "FOU-001", "c": "CLI-100"}),
    ("C3", "Degré des plateformes (entrant/sortant) avec OPTIONAL MATCH : hubs du réseau",
     """MATCH (p:Plateforme)
        OPTIONAL MATCH (p)<-[i:ROUTE_VERS]-()
        WITH p, count(i) AS entrants
        OPTIONAL MATCH (p)-[o:ROUTE_VERS]->()
        RETURN p.site_id AS plateforme, p.ville AS ville, entrants, count(o) AS sortants,
               entrants + count(o) AS degre ORDER BY degre DESC LIMIT 10"""),
    ("C4", "Clients mono-desservis (une seule plateforme) : point de fragilité du dernier kilomètre",
     """MATCH (c:Client)<-[:DESSERT]-(p:Plateforme)
        WITH c, collect(p.site_id) AS plateformes
        WHERE size(plateformes) = 1
        RETURN plateformes[0] AS plateforme_unique, count(c) AS nb_clients, collect(c.site_id)[..5] AS exemples
        ORDER BY nb_clients DESC"""),
    ("C5", "Produits à source unique dont le fournisseur a un score RSE < 60 (motif à 3 nœuds)",
     """MATCH (cat:Categorie)<-[:APPARTIENT_A]-(p:Produit)<-[:FOURNIT]-(f:Fournisseur)
        WITH p, cat, collect(f) AS fs WHERE size(fs) = 1 AND fs[0].score_rse < 60
        RETURN p.sku AS sku, p.libelle AS produit, cat.nom AS categorie, fs[0].site_id AS fournisseur,
               fs[0].score_rse AS score_rse ORDER BY score_rse"""),
    ("C6", "Ruptures : stocks sous le seuil et entrepôts voisins (1 saut) qui possèdent le produit",
     """MATCH (e:Entrepot)-[s:STOCKE]->(p:Produit) WHERE s.quantite < s.seuil
        OPTIONAL MATCH (e)-[:ROUTE_VERS]-(e2:Entrepot)-[s2:STOCKE]->(p) WHERE s2.quantite > s2.seuil
        RETURN e.site_id AS entrepot, p.sku AS sku, s.quantite AS stock, s.seuil AS seuil,
               collect(DISTINCT e2.site_id) AS entrepots_secours ORDER BY stock LIMIT 15"""),
    ("C7", "Chaînes 100 % bas carbone : fournisseur -> entrepôt par RAIL/FLUVIAL puis plateforme (motif + all())",
     """MATCH p = (f:Fournisseur)-[r1:ROUTE_VERS]->(e:Entrepot)-[r2:ROUTE_VERS]->(pl:Plateforme)
        WHERE all(r IN [r1, r2] WHERE r.mode IN ['RAIL', 'FLUVIAL'])
        RETURN f.site_id AS fournisseur, e.site_id AS entrepot, pl.site_id AS plateforme,
               round(r1.co2_kg + r2.co2_kg, 1) AS co2_kg ORDER BY co2_kg LIMIT 10"""),
    ("C8", "Comparaison des modes : CO2 moyen par tonne.km et coût moyen par km (agrégation sur relations)",
     """MATCH ()-[r:ROUTE_VERS]->()
        RETURN r.mode AS mode, count(r) AS troncons, round(avg(r.co2_kg / (r.distance_km * 10)), 4) AS kgco2_par_tkm,
               round(avg(r.cout_eur / r.distance_km), 2) AS eur_par_km, round(sum(r.distance_km)) AS km_total
        ORDER BY kgco2_par_tkm"""),
    ("C9", "UNWIND : nombre de sites par type pour une liste de villes",
     """UNWIND $villes AS v
        MATCH (s:Site)-[:SITUE_A]->(:Ville {nom: v})
        RETURN v AS ville, s.type AS type, count(*) AS n ORDER BY ville, n DESC""",
     {"villes": ["Lyon", "Paris", "Marseille", "Lille"]}),
    ("C10", "Simulation de fermeture : clients encore atteignables depuis un fournisseur si une plateforme est exclue",
     """MATCH (f:Fournisseur {site_id: $f})
        MATCH p = (f)-[:ROUTE_VERS*1..6]->(c:Client)
        WHERE none(n IN nodes(p) WHERE n.site_id = $ferme)
        RETURN count(DISTINCT c) AS clients_atteignables_sans_site""",
     {"f": "FOU-001", "ferme": "ENT-014"}),
    ("C11", "Recommandation de sourcing : fournisseurs alternatifs d'une même catégorie mieux notés en RSE",
     """MATCH (c:Client {site_id: $c})-[a:A_COMMANDE]->(p:Produit)<-[:FOURNIT]-(f:Fournisseur)
        MATCH (p)-[:APPARTIENT_A]->(cat)<-[:APPARTIENT_A]-(:Produit)<-[:FOURNIT]-(alt:Fournisseur)
        WHERE alt.score_rse > f.score_rse + 15
        RETURN p.libelle AS produit, a.quantite AS quantite, f.site_id AS fournisseur_actuel, f.score_rse AS rse_actuel,
               collect(DISTINCT alt.site_id)[..3] AS alternatives ORDER BY quantite DESC LIMIT 5""",
     {"c": "CLI-010"}),
    ("C12", "Boucles logistiques : cycles de 3 plateformes reliées entre elles (motif cyclique)",
     """MATCH (a:Plateforme)-[:ROUTE_VERS]->(b:Plateforme)-[:ROUTE_VERS]->(c:Plateforme)-[:ROUTE_VERS]->(a)
        WHERE a.site_id < b.site_id AND a.site_id < c.site_id
        RETURN a.site_id AS p1, b.site_id AS p2, c.site_id AS p3 LIMIT 10"""),
]


def profile_before_after(session):
    """PROFILE d'une recherche de clients par ville, sans puis avec index sur :Client(ville)."""
    q = "PROFILE MATCH (c:Client) WHERE c.ville = 'Lyon' RETURN count(c) AS n"

    def total_db_hits(plan):
        return plan.get("dbHits", 0) + sum(total_db_hits(c) for c in plan.get("children", []))

    def ops(plan):
        return [plan["operatorType"].split("@")[0]] + [o for c in plan.get("children", []) for o in ops(c)]

    session.run("DROP INDEX client_ville IF EXISTS").consume()
    s = session.run(q).consume()
    avant = {"operateurs": ops(s.profile), "db_hits": total_db_hits(s.profile)}
    session.run("CREATE INDEX client_ville IF NOT EXISTS FOR (c:Client) ON (c.ville)").consume()
    session.run("CALL db.awaitIndexes(60)").consume()
    s = session.run(q).consume()
    apres = {"operateurs": ops(s.profile), "db_hits": total_db_hits(s.profile)}
    return {"requete": q, "avant_index": avant, "apres_index": apres}


def main():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    out = []
    with driver.session() as s:
        for qid, desc, cypher, *params in QUERIES:
            t0 = time.perf_counter()
            rows = s.run(cypher, **(params[0] if params else {})).data()
            ms = (time.perf_counter() - t0) * 1000
            out.append({"id": qid, "description": desc, "cypher": " ".join(cypher.split()),
                        "nb_resultats": len(rows), "duree_ms": round(ms, 1), "extrait": rows[:5]})
            print(f"{qid:4s} {len(rows):4d} lignes {ms:8.1f} ms | {json.dumps(rows[:1], ensure_ascii=False)[:150]}")
        prof = profile_before_after(s)
    driver.close()
    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / "cypher_queries.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUTPUT_DIR / "neo4j_profile.json").write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PROFILE avant :", prof["avant_index"])
    print("PROFILE après :", prof["apres_index"])


if __name__ == "__main__":
    main()
