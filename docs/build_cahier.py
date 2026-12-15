"""Génère docs/Cahier_des_charges_GreenChain.pdf (HTML -> PDF via Chrome headless) à partir des résultats réels."""
import base64
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mongo.schemas import INDEXES  # noqa: E402
from neo4j_db.queries import QUERIES as CQ  # noqa: E402
from mongo import queries as MQ  # noqa: E402

OUT = ROOT / "outputs"
R = json.loads((OUT / "algorithmes_resultats.json").read_text(encoding="utf-8"))
MEX = json.loads((OUT / "mongo_explain.json").read_text(encoding="utf-8"))
NPR = json.loads((OUT / "neo4j_profile.json").read_text(encoding="utf-8"))
CQR = {q["id"]: q for q in json.loads((OUT / "cypher_queries.json").read_text(encoding="utf-8"))}
MQR = {q["id"]: q for q in json.loads((OUT / "mongo_queries.json").read_text(encoding="utf-8"))}


def img(path, width="100%"):
    b = base64.b64encode(Path(path).read_bytes()).decode()
    return f'<img src="data:image/png;base64,{b}" style="width:{width}">'


def table(head, rows, cls=""):
    h = "".join(f"<th>{x}</th>" for x in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>'


def fr(x, d=2):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


E = '<span class="tag ex">EXIGENCE</span>'
P = '<span class="tag pr">PROPOSITION</span>'
H = '<span class="tag hy">HYPOTHÈSE</span>'

dij = R["dijkstra"]
crit_lbl = {"cout_eur": "Coût", "duree_h": "Délai", "co2_kg": "CO2", "score": "Score composite (1/3 chacun)", "sauts_bfs": "Nb de sauts (BFS)"}
dij_rows = [[crit_lbl[k], fr(v["cout_eur"]), fr(v["duree_h"]), fr(v["co2_kg"]), v["sauts"], " / ".join(sorted(set(v["modes"]))).lower(),
             "oui" if v.get("validation_bellman_ford") else "—"] for k, v in dij.items()]
yen_rows = [[i, fr(y["cout_eur"]), fr(y["duree_h"]), fr(y["co2_kg"]), " → ".join(y["chemin"][1:-1])] for i, y in enumerate(R["yen"], 1)]
cent = R["centralite"]
bc_rows = [[t["site_id"], t["type"].capitalize(), t["ville"], fr(t["betweenness"], 4), fr(t["degre"], 4), t["rang_degre"]] for t in cent["top_betweenness"]]
rup_rows = [[r["strategie"], r["site_ferme"], r["type"].capitalize(), r["paires_impactees"], r["paires_coupees"],
             fr(r["hausse_moyenne_pct"], 1) + " %", fr(r["hausse_max_pct"], 1) + " %"] for r in R["ruptures"]]

mongo_q_rows = []
for fn in MQ.QUERIES:
    d = fn.__doc__.strip()
    code, desc = d.split(" — ", 1)
    q = MQR[fn.__name__]
    mongo_q_rows.append([code.split(" ")[0], code[code.find("(") + 1:code.find(")")] if "(" in code else "", desc, q["nb_resultats"], fr(q["duree_ms"], 1)])
cy_rows = [[q[0], html.escape(q[1]), CQR[q[0]]["nb_resultats"], fr(CQR[q[0]]["duree_ms"], 1)] for q in CQ]
idx_rows = [[c, ", ".join(f"{k}:{v}" for k, v in keys), o.get("name"), "oui" if o.get("unique") else "non"] for c, keys, o in INDEXES]

SHOTS = [
    ("Page 1 — Vue d'ensemble", "Indicateurs clés : nombre de sites, tronçons, commandes, CO2 transport (agrégation $facet), commandes par statut, CO2 par région ($lookup) et carte du réseau."),
    ("Page 2 — Itinéraires (Dijkstra / Yen)", "Choix origine/destination, pondérations coût/délai/CO2 du score composite, tableau des itinéraires optimaux par critère, carte des chemins et k alternatives de Yen."),
    ("Page 3 — Sites critiques (betweenness)", "Top 10 betweenness, comparaison au degré (Spearman, recouvrement), validation de l'approximation k=100, carte où la taille des nœuds est proportionnelle à la centralité."),
    ("Page 4 — Simulation de rupture", "Sélection d'un site à fermer (par défaut le plus central), indicateurs d'impact sur N paires fournisseur → client, itinéraire de contournement avant/après."),
    ("Page 5 — Requêtes MongoDB", "Exécution interactive des 10 requêtes documentées et mesure explain('executionStats') avant/après index."),
    ("Page 6 — Requêtes Cypher", "Exécution interactive des 12 requêtes Cypher, affichage du code et mesure PROFILE avant/après index."),
]
shots_html = "".join(f'<div class="shot"><h3>{t}</h3><p>{d}</p>{img(OUT / "screens" / f"page{i}.png")}</div>'
                     for i, (t, d) in enumerate(SHOTS, 1))

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: 'Inter','DejaVu Sans',Arial,sans-serif; font-size: 10pt; color:#1d2b2a; line-height:1.45; }
h1 { color:#1b4d47; font-size:19pt; border-bottom:3px solid #2a9d8f; padding-bottom:4px; margin-top:0; page-break-before: always; }
h1.first { page-break-before: avoid; }
h2 { color:#2a7f74; font-size:13pt; margin:16px 0 6px; }
h3 { color:#264653; font-size:11pt; margin:10px 0 4px; }
table { width:100%; border-collapse:collapse; margin:6px 0 10px; font-size:8.6pt; page-break-inside:auto; }
tr { page-break-inside:avoid; }
th { background:#2a9d8f; color:white; text-align:left; padding:4px 5px; }
td:first-child { white-space:nowrap; }
td { border-bottom:1px solid #dfe7e6; padding:3.5px 5px; vertical-align:top; }
tbody tr:nth-child(even) td { background:#f4f9f8; }
code, pre { font-family:'DejaVu Sans Mono',monospace; font-size:8pt; }
pre { background:#f3f5f5; border-left:3px solid #2a9d8f; padding:7px 9px; white-space:pre-wrap; page-break-inside:avoid; }
.tag { font-size:7pt; font-weight:bold; padding:1px 5px; border-radius:3px; color:white; vertical-align:middle; }
.ex { background:#c0392b; } .pr { background:#2a7f74; } .hy { background:#b7791f; }
.cover { height:250mm; display:flex; flex-direction:column; justify-content:center; text-align:center; }
.cover .logo { font-size:46pt; color:#2a9d8f; font-weight:800; letter-spacing:1px; }
.cover .sub { font-size:14pt; color:#264653; margin-top:6px; }
.cover .doc { font-size:22pt; margin-top:40px; color:#1b4d47; font-weight:700; }
.cover .meta { margin-top:50px; font-size:10pt; color:#555; line-height:1.8; }
.box { border:1px solid #2a9d8f; background:#eef8f6; border-radius:6px; padding:8px 12px; margin:8px 0; page-break-inside:avoid; }
.warn { border-color:#b7791f; background:#fdf6e9; }
.kpis { display:flex; gap:8px; margin:8px 0; }
.kpi { flex:1; border:1px solid #cfe3e0; border-radius:6px; padding:6px; text-align:center; }
.kpi b { display:block; font-size:16pt; color:#2a7f74; }
.arch { display:flex; gap:10px; align-items:stretch; margin:10px 0; }
.layer { flex:1; border:2px solid #2a9d8f; border-radius:8px; padding:6px; background:#f4f9f8; font-size:8pt; }
.arch .arrow { font-size:12pt; }
.layer h4 { margin:0 0 4px; color:#1b4d47; font-size:10pt; }
.arrow { align-self:center; font-size:18pt; color:#2a9d8f; }
.shot { page-break-inside:avoid; margin-bottom:12px; }
.shot img { border:1px solid #ccc; }
.toc li { margin:2px 0; }
figure { margin:8px 0; page-break-inside:avoid; text-align:center; }
figcaption { font-size:8.5pt; color:#555; font-style:italic; }
"""

ex_avant, ex_apres = MEX["avant_index"], MEX["apres_index"]
np_avant, np_apres = NPR["avant_index"], NPR["apres_index"]

HTML = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><style>{CSS}</style></head><body>

<div class="cover">
  <div class="logo">🌿 GreenChain</div>
  <div class="sub">Sustainable Supply Chain Optimization &amp; Carbon Intelligence Platform</div>
  <div class="doc">Cahier des charges détaillé</div>
  <div class="sub">Projet NoSQL : documents (MongoDB) et graphes (Neo4j)<br>Sujet 4 : Optimisation d'une chaîne logistique</div>
  <div class="meta">Algorithmes : Dijkstra et Betweenness Centrality (Python NetworkX)<br>
  Version 1.0, 12 décembre 2026<br>
  Toutes les données utilisées sont synthétiques.</div>
</div>

<h1 class="first" style="page-break-before:always">Sommaire</h1>
<ol class="toc">
<li>Présentation du projet : nom, contexte, problématique, objectifs, périmètre</li>
<li>Exigences du professeur et réponses de GreenChain</li>
<li>Justification des modèles : relationnel, documents ou graphe</li>
<li>Hypothèses et données synthétiques</li>
<li>Modèle MongoDB : 7 collections, validations, index, volumes</li>
<li>Modèle Neo4j : labels, relations, contraintes, volumes</li>
<li>Synchronisation MongoDB vers Neo4j (MERGE)</li>
<li>Requêtes MongoDB (10) et Cypher (12)</li>
<li>Algorithmes de graphes : Dijkstra, Yen, Betweenness Centrality, simulation de rupture</li>
<li>Besoins fonctionnels et non fonctionnels</li>
<li>Architecture technique : Python, Streamlit, Docker</li>
<li>Maquettes de l'interface, page par page</li>
<li>Tests de performance : explain et PROFILE</li>
<li>Plan de réalisation (planning)</li>
<li>Livrables et critères d'acceptation</li>
<li>Limites, risques et évolutions</li>
</ol>
<div class="box"><b>Convention de lecture.</b> {E} désigne une exigence imposée par le sujet du professeur.
{P} désigne un choix de conception proposé par l'équipe. {H} désigne une hypothèse de modélisation, à valider ou à remplacer par des données réelles.</div>

<h1>1. Présentation du projet</h1>
<h2>1.1 Nom du projet</h2>
<p><b>GreenChain : Sustainable Supply Chain Optimization &amp; Carbon Intelligence Platform.</b> GreenChain est une plateforme d'aide à la décision logistique.
Elle optimise les itinéraires de transport selon trois critères, le <b>coût</b>, le <b>délai</b> et les <b>émissions de CO2</b>, et elle repère les points de fragilité d'un réseau d'approvisionnement.</p>
<h2>1.2 Contexte</h2>
<p>Un distributeur multi-catégories fictif opère en France et dans les pays limitrophes. Ses marchandises partent de 70 fournisseurs, passent par 7 terminaux portuaires,
40 entrepôts et 40 plateformes de distribution, puis sont livrées à 200 clients professionnels. Les transports combinent la route, le rail, le fluvial et le maritime.
L'entreprise doit réduire ses coûts et ses délais. Elle doit aussi mesurer et réduire son empreinte carbone, conformément aux obligations de reporting extra-financier et au scope 3 des bilans carbone.</p>
<h2>1.3 Problématique {E}</h2>
<div class="box">Comment optimiser les itinéraires et repérer les points de fragilité d'un réseau logistique ?</div>
<p>GreenChain ajoute une dimension carbone à cette problématique : comment arbitrer de façon explicable entre le coût, le délai et le CO2, et que se passe-t-il quand une plateforme critique est indisponible ?</p>
<h2>1.4 Objectifs de l'application</h2>
{table(["N°", "Objectif", "Indicateur de réussite", "Statut"], [
 ["O1", "Calculer l'itinéraire optimal entre un fournisseur et un client selon le coût, le délai, le CO2 ou un score composite", "Dijkstra exécuté en NetworkX, résultat validé par Bellman-Ford", E + " " + P],
 ["O2", "Proposer des itinéraires alternatifs classés", "k = 5 chemins de Yen, sans doublon, triés", P],
 ["O3", "Identifier les plateformes et entrepôts critiques", "Top 10 de la betweenness centrality, comparée au degré", E],
 ["O4", "Simuler une rupture (fermeture fictive d'un site) et mesurer l'impact", "Itinéraires dégradés ou coupés, hausse du délai", E],
 ["O5", "Gérer les données métier riches : commandes, stocks, fournisseurs, clients", "7 collections validées par $jsonSchema", E],
 ["O6", "Restituer les résultats dans un tableau de bord interactif", "6 pages Streamlit connectées aux deux bases", E],
])}
<h2>1.5 Périmètre</h2>
{table(["Inclus dans le périmètre", "Hors périmètre"], [[
 "Réseau multimodal (route, rail, fluvial, maritime) ; commandes avec lignes imbriquées ; stocks par entrepôt ; fournisseurs avec données RSE ; itinéraires multicritères ; centralité ; simulation de rupture ; tableau de bord ; conteneurisation Docker",
 "Données réelles d'entreprise ; planification des tournées (VRP) ; gestion des capacités en temps réel ; horaires et congestion ; facturation ; authentification multi-utilisateurs ; mise en production"]])}

<h1>2. Exigences du professeur et réponses de GreenChain</h1>
<p>Le tableau suivant reprend une à une les exigences techniques obligatoires du sujet (section 3), puis le travail avancé attendu (section 4) et les livrables (section 5). Pour chacune, il indique la réponse prévue et la valeur effectivement obtenue à l'exécution.</p>
{table(["Composante", "Exigence minimale (prof)", "Réponse GreenChain", "Obtenu"], [
 ["Choix des modèles", "Justification relationnel / documents / graphe pour chaque besoin", "Matrice de justification par besoin (§3)", "9 besoins justifiés"],
 ["Modélisation MongoDB", "4 collections, imbrication ou référence justifiée, schémas $jsonSchema", "7 collections, toutes avec $jsonSchema strict (§5)", "7 / 4"],
 ["Modélisation Neo4j", "5 catégories de nœuds et 5 types de relations", "9 labels (dont :Site commun) et 7 types de relations (§6)", "9 / 5 et 7 / 5"],
 ["Volume", "1 000 documents, 500 nœuds, 1 500 relations", "Générateur synthétique déterministe (graine 42)", "3 709 docs, 504 nœuds, 5 939 relations"],
 ["Intégrité", "Identifiants métier uniques, index uniques MongoDB, contraintes et index Neo4j", "9 index uniques MongoDB ; 5 contraintes d'unicité et 3 index Neo4j", "Conforme"],
 ["Données", "Import JSON ou CSV ; données ouvertes ou synthétiques", "Import JSON ; données synthétiques sur des villes réelles", "Conforme"],
 ["Synchronisation", "Script rejouable de MongoDB vers Neo4j, sans doublons (MERGE)", "sync_mongo_to_neo4j.py : UNWIND + MERGE par lots", "2 exécutions = mêmes volumes"],
 ["Requêtes MongoDB", "8 requêtes documentées dont 3 pipelines d'agrégation", "10 requêtes, dont 5 pipelines ($group, $lookup, $unwind, $facet, $bucket)", "10 / 8 et 5 / 3"],
 ["Cypher", "10 requêtes documentées ; parcours de longueur variable et motifs complexes", "12 requêtes (*1..6, shortestPath, cycles, motifs à 4 nœuds)", "12 / 10"],
 ["Algorithmes", "2 algorithmes de graphes pertinents (Python ou GDS)", "Dijkstra et Betweenness Centrality en NetworkX, plus Yen en bonus", "Exécutés et validés"],
 ["Performance", "Mesures explain et PROFILE avant et après index", f"MongoDB : {ex_avant['docsExamined']} → {ex_apres['docsExamined']} documents examinés ; Neo4j : {np_avant['db_hits']} → {np_apres['db_hits']} db hits", "Mesuré"],
 ["Application", "Python connecté aux deux bases", "pymongo et driver neo4j officiel ; repli JSON", "Conforme"],
 ["Interface", "Tableau de bord ou interface interactive", "Streamlit, 6 pages (§12)", "Conforme"],
 ["Évaluation", "Validation des résultats et analyse des limites", "Tests pytest, Bellman-Ford, graphes jouets, limites (§16)", "6 tests réussis"],
])}
<h2>2.1 Travail avancé attendu (section 4 du sujet)</h2>
{table(["Attendu", "Mise en œuvre dans GreenChain"], [
 ["MongoDB : $group, $lookup, $unwind, $facet ; index composés ; explain(\"executionStats\")", "P1 à P5 ; index composé ESR (client_id, statut, date_commande) ; mesure explain avant/après"],
 ["Cypher : motifs complexes, multi-sauts ; MATCH, OPTIONAL MATCH, WITH, WHERE, UNWIND, COLLECT, agrégations", "C1 à C12 couvrent chacune de ces clauses (voir §8)"],
 ["Graphes : chemins, communautés, similarités ou nœuds centraux", "Plus courts chemins (Dijkstra, Yen) et nœuds centraux (betweenness)"],
 ["Comparaison d'au moins deux approches", "Dijkstra pondéré vs BFS en nombre de sauts (shortestPath Cypher) ; betweenness vs degré ; betweenness exacte vs approchée"],
 ["Raisonnement critique", "Interprétation des arbitrages coût/délai/CO2 et analyse des limites"],
 ["Bonus : ML, API REST ou visualisation interactive avancée", "Visualisation interactive Streamlit avec cartes ; API REST FastAPI en évolution (§16)"],
])}

<h1>3. Justification des modèles par besoin</h1>
<p>Pour chaque besoin, le tableau compare les trois modèles possibles et indique celui retenu {E}.</p>
{table(["Besoin", "Relationnel (SQL)", "Documents (MongoDB)", "Graphe (Neo4j)", "Choix"], [
 ["Commandes avec lignes variables", "2 tables et une jointure systématique", "Lignes imbriquées, lues en une seule fois", "Peu adapté", "<b>MongoDB</b>"],
 ["Fiches fournisseurs (certifications, bilan carbone optionnel)", "Nombreuses colonnes NULL ou tables EAV", "Schéma souple, validé par $jsonSchema", "Possible, mais lourd", "<b>MongoDB</b>"],
 ["Stocks par entrepôt avec lots (DLC) pour le frais", "Table de lots séparée", "Tableau lots[] imbriqué", "Non", "<b>MongoDB</b>"],
 ["Indicateurs (CA, CO2 par région, tableaux de bord)", "GROUP BY performant", "Pipelines d'agrégation, $facet", "Agrégations possibles", "<b>MongoDB</b>"],
 ["Itinéraires multi-étapes entre sites", "CTE récursives coûteuses et peu lisibles", "$graphLookup limité, sans pondération", "Parcours natif de relations", "<b>Neo4j + NetworkX</b>"],
 ["Sites critiques (centralité)", "Impossible en SQL standard", "Non", "Algorithmes de graphes", "<b>Neo4j + NetworkX</b>"],
 ["Simulation de rupture (exclure un nœud)", "Recalcul complet complexe", "Non", "Filtre none() sur un chemin", "<b>Neo4j + NetworkX</b>"],
 ["Dépendances fournisseur → produit → client", "3 jointures ou plus", "Références multiples", "Motif de chemin direct", "<b>Neo4j</b>"],
 ["Référentiel des tronçons (source de vérité)", "Adapté", "Adapté, avec validation", "Copie synchronisée", "<b>MongoDB → Neo4j</b>"],
])}
<div class="box"><b>Principe de répartition {P}.</b> MongoDB est la <i>source de vérité</i> pour toutes les données métier, y compris le référentiel des tronçons.
Neo4j est une <i>projection</i> du réseau, alimentée par le script de synchronisation et dédiée aux parcours.
NetworkX charge le sous-graphe de transport depuis Neo4j pour exécuter Dijkstra et la betweenness. Le calcul est en mémoire, sans plugin GDS, et identique en local ou sous Docker.</div>

<h1>4. Hypothèses et données synthétiques</h1>
<div class="box warn"><b>Données 100 % synthétiques.</b> Les noms d'entreprises, les commandes, les stocks, les prix et les tarifs sont générés par
<code>data/generate_data.py</code> (graine aléatoire 42, donc un résultat reproductible). Les 42 villes et leurs coordonnées GPS sont réelles et approximatives. Elles servent uniquement à obtenir des distances plausibles.
<b>Aucun résultat chiffré ne doit être interprété comme une donnée réelle.</b></div>
<h2>4.1 Paramètres de transport par mode {H}</h2>
{table(["Mode", "Coût (€/t.km)", "Vitesse moyenne (km/h)", "Émissions (kg CO2e/t.km)", "Facteur de détour", "Temps fixe (h)"], [
 ["Route (camion)", "0,085", "65", "0,090", "1,25", "1 (chargement)"],
 ["Rail (fret)", "0,050", "45", "0,020", "1,30", "6 (transbordement)"],
 ["Fluvial", "0,035", "12", "0,030", "1,45", "8"],
 ["Maritime (cabotage)", "0,020", "28", "0,012", "1,60", "12"],
])}
<p>Pour chaque tronçon, les valeurs sont calculées ainsi : distance = distance à vol d'oiseau (haversine) × facteur de détour ; durée = distance / vitesse + temps fixe (± 20 %) ;
coût = distance × 10 t × coût unitaire (± 15 %) + 60 € de forfait ; CO2 = distance × 10 t × facteur d'émission. Les envois de référence pèsent 10 tonnes {H}.
Les facteurs d'émission sont des ordres de grandeur inspirés des valeurs publiques de la Base Empreinte de l'ADEME. Ils sont à remplacer par les valeurs officielles en cas d'usage réel.</p>
<h2>4.2 Topologie générée {H}</h2>
<ul>
<li>Chaque fournisseur est relié aux 3 entrepôts ou ports les plus proches. Chaque port est relié aux 4 entrepôts les plus proches, dans les deux sens, et les ports sont reliés entre eux par cabotage.</li>
<li>Chaque entrepôt est relié aux 4 plateformes les plus proches et aux 2 entrepôts voisins. Chaque plateforme est reliée aux 3 plateformes voisines, dans les deux sens.</li>
<li>Pour le dernier kilomètre, chaque client est livré par 2 plateformes. Environ 15 % des clients ne sont livrés que par une seule plateforme, ce qui crée volontairement des points de fragilité.</li>
<li>Le rail et le fluvial ne sont proposés que si les deux extrémités disposent de l'accès correspondant (gare fret ou voie navigable).</li>
</ul>
<div class="kpis"><div class="kpi"><b>3 709</b>documents MongoDB</div><div class="kpi"><b>504</b>nœuds Neo4j</div>
<div class="kpi"><b>5 939</b>relations Neo4j</div><div class="kpi"><b>1 452</b>tronçons multimodaux</div></div>

<h1>5. Modèle MongoDB</h1>
<h2>5.1 Collections et volumes {E}</h2>
{table(["Collection", "Rôle", "Documents", "Champs principaux", "Imbrication / référence (justification)"], [
 ["sites", "Entrepôts, plateformes, ports", "87", "site_id, type, nom, ville, region, coord{{lat,lon}}, coord_geo (GeoJSON), capacite_palettes, equipements[], acces{{rail,fluvial,maritime}}, energie{{}}?", "coord et acces sont <b>imbriqués</b> (toujours lus avec le site)"],
 ["fournisseurs", "Fiches fournisseurs et données RSE", "70", "fournisseur_id, raison_sociale, categorie, pays, coord, certifications[], score_rse, contact{{}}, bilan_carbone{{scope1..3}}?, engagement_sbti?", "bilan_carbone <b>imbriqué et optionnel</b> (attributs variables)"],
 ["clients", "Clients professionnels", "200", "client_id, nom, segment, ville, region, coord, adresse{{rue,cp,ville}}, preferences{{livraison_bas_carbone, creneau}}, volume_colis_mois?", "adresse et preferences <b>imbriquées</b>"],
 ["produits", "Catalogue", "100", "sku, libelle, categorie, poids_kg, prix_unitaire, fournisseurs[] (références), empreinte_kgco2e_unite, temperature{{}}?, matiere_dangereuse{{}}?", "fournisseurs[] en <b>référence</b> (relation N-N, fiche partagée)"],
 ["routes", "Référentiel des tronçons de transport", "1 452", "route_id, origine, destination (références), mode, distance_km, duree_h, cout_eur, co2_kg, capacite_hebdo_t, actif", "<b>références</b> vers sites, fournisseurs et clients ; collection projetée dans Neo4j"],
 ["stocks", "Niveau de stock par entrepôt et produit", "600", "stock_id, site_id, sku (références), quantite, seuil_reappro, maj, lots[{{lot,dlc,quantite}}]?", "lots[] <b>imbriqués</b> (cycle de vie commun)"],
 ["commandes", "Commandes clients", "1 200", "commande_id, client_id (réf.), date_commande, statut, lignes[{{sku,libelle,quantite,prix_unitaire,montant}}], montant_total, poids_total_kg, entrepot_expedition, plateforme_livraison, transport{{mode_principal,co2_estime_kg}}, livraison{{}}?, incident{{}}?", "lignes[] <b>imbriquées</b> (lues et écrites avec la commande ; libellé et prix figés à la date de commande)"],
])}
<h2>5.2 Validation $jsonSchema (extrait : collection commandes) {E}</h2>
<pre>db.createCollection("commandes", {{ validationLevel: "strict", validationAction: "error",
  validator: {{ $jsonSchema: {{ bsonType: "object",
    required: ["commande_id","client_id","date_commande","statut","lignes","montant_total"],
    properties: {{
      commande_id:   {{ bsonType: "string", pattern: "^CMD-[0-9]{{5}}$" }},
      date_commande: {{ bsonType: "date" }},
      statut:        {{ enum: ["CREEE","PREPAREE","EXPEDIEE","LIVREE","ANNULEE"] }},
      lignes: {{ bsonType: "array", minItems: 1, items: {{ bsonType: "object",
                required: ["sku","quantite","prix_unitaire"],
                properties: {{ quantite: {{ bsonType: "int", minimum: 1 }} }} }} }},
      montant_total: {{ bsonType: "double", minimum: 0 }} }} }} }} }})</pre>
<p>Les sept collections ont un validateur équivalent : motifs d'identifiants, énumérations, bornes numériques et champs obligatoires.
Un test automatique insère un tronçon dont le mode est « TELEPORTATION ». Il est bien <b>rejeté</b> (WriteError).</p>
<h2>5.3 Index ({len(INDEXES)} index, dont {sum(1 for i in INDEXES if i[2].get('unique'))} uniques) {E}</h2>
{table(["Collection", "Clés", "Nom", "Unique"], idx_rows)}

<h1>6. Modèle Neo4j</h1>
<h2>6.1 Labels de nœuds {E}</h2>
{table(["Label", "Nb de nœuds", "Propriétés", "Source MongoDB"], [
 [":Fournisseur (+ :Site)", "70", "site_id, nom, ville, pays, lat, lon, score_rse, certifications", "fournisseurs"],
 [":Port (+ :Site)", "7", "site_id, nom, type, ville, region, lat, lon, capacite", "sites (type PORT)"],
 [":Entrepot (+ :Site)", "40", "idem", "sites (type ENTREPOT)"],
 [":Plateforme (+ :Site)", "40", "idem", "sites (type PLATEFORME)"],
 [":Client (+ :Site)", "200", "site_id, nom, segment, ville, region, lat, lon, prefere_bas_carbone", "clients"],
 [":Produit", "100", "sku, libelle, poids_kg, prix, empreinte", "produits"],
 [":Ville", "41", "nom, region, pays", "dérivé des adresses"],
 [":Categorie", "6", "nom", "dérivé des produits"],
 ["<b>Total</b>", "<b>504</b>", "", ""],
])}
<p>Le label commun <code>:Site</code> porte la contrainte d'unicité <code>site_id</code> pour tous les nœuds du réseau de transport. C'est ce label qui forme le sous-graphe chargé dans NetworkX {P}.</p>
<h2>6.2 Types de relations {E}</h2>
{table(["Relation", "Nombre", "Propriétés", "Signification"], [
 ["(:Site)-[:ROUTE_VERS]->(:Site)", "1 452", "route_id, mode, distance_km, duree_h, cout_eur, co2_kg", "Tronçon de transport orienté (graphe pondéré des algorithmes)"],
 ["(:Client)-[:A_COMMANDE]->(:Produit)", "2 872", "nb_commandes, quantite", "Demande agrégée depuis les commandes"],
 ["(:Entrepot)-[:STOCKE]->(:Produit)", "600", "quantite, seuil", "Niveau de stock"],
 ["(:Plateforme)-[:DESSERT]->(:Client)", "379", "", "Desserte du dernier kilomètre"],
 ["(:Site)-[:SITUE_A]->(:Ville)", "357", "", "Localisation"],
 ["(:Fournisseur)-[:FOURNIT]->(:Produit)", "179", "", "Sourcing"],
 ["(:Produit)-[:APPARTIENT_A]->(:Categorie)", "100", "", "Classification"],
 ["<b>Total</b>", "<b>5 939</b>", "", ""],
])}
<h2>6.3 Contraintes et index {E}</h2>
<pre>CREATE CONSTRAINT site_id       IF NOT EXISTS FOR (s:Site)      REQUIRE s.site_id IS UNIQUE;
CREATE CONSTRAINT produit_sku   IF NOT EXISTS FOR (p:Produit)   REQUIRE p.sku IS UNIQUE;
CREATE CONSTRAINT ville_nom     IF NOT EXISTS FOR (v:Ville)     REQUIRE v.nom IS UNIQUE;
CREATE CONSTRAINT categorie_nom IF NOT EXISTS FOR (c:Categorie) REQUIRE c.nom IS UNIQUE;
CREATE CONSTRAINT route_id      IF NOT EXISTS FOR ()-[r:ROUTE_VERS]-() REQUIRE r.route_id IS UNIQUE;
CREATE INDEX site_type    IF NOT EXISTS FOR (s:Site) ON (s.type);
CREATE INDEX route_mode   IF NOT EXISTS FOR ()-[r:ROUTE_VERS]-() ON (r.mode);
CREATE INDEX client_ville IF NOT EXISTS FOR (c:Client) ON (c.ville);   // mesuré avec PROFILE (§13)</pre>

<h1>7. Synchronisation MongoDB vers Neo4j (MERGE)</h1>
<p>Le script <code>neo4j_db/sync_mongo_to_neo4j.py</code> est <b>rejouable et ne crée pas de doublons</b> {E}. Il procède ainsi :</p>
<ol>
<li>Il crée les contraintes et les index avec <code>IF NOT EXISTS</code>.</li>
<li>Il lit les collections MongoDB, puis envoie les données par lots de 500 lignes avec <code>UNWIND $rows</code>.</li>
<li>Il utilise <code>MERGE</code> sur l'identifiant métier, suivi de <code>SET</code> pour les propriétés. Une modification dans MongoDB met donc à jour le nœud existant au lieu d'en créer un nouveau.</li>
<li>Les relations sont fusionnées par leur identifiant (<code>route_id</code>) ou par le couple d'extrémités.</li>
<li>La demande <code>A_COMMANDE</code> est calculée par un pipeline d'agrégation MongoDB avant l'envoi.</li>
</ol>
<pre>UNWIND $rows AS r
MATCH (a:Site {{site_id: r.origine}}), (b:Site {{site_id: r.destination}})
MERGE (a)-[e:ROUTE_VERS {{route_id: r.route_id}}]->(b)
SET e.mode = r.mode, e.distance_km = r.distance_km, e.duree_h = r.duree_h,
    e.cout_eur = r.cout_eur, e.co2_kg = r.co2_kg</pre>
<div class="box"><b>Vérification réalisée.</b> Deux exécutions successives donnent exactement le même résultat : 504 nœuds et 5 939 relations. Aucun doublon n'est créé.</div>

<h1>8. Requêtes documentées</h1>
<h2>8.1 MongoDB : 10 requêtes, dont 5 pipelines d'agrégation {E}</h2>
{table(["Id", "Type", "Objectif métier", "Résultats", "ms"], mongo_q_rows)}
<pre>// P2 : CO2 et ponctualité par région ($lookup + $group + $cond)
db.commandes.aggregate([
 {{ $lookup: {{ from: "clients", localField: "client_id", foreignField: "client_id", as: "c" }} }},
 {{ $unwind: "$c" }},
 {{ $group: {{ _id: "$c.region", commandes: {{ $sum: 1 }}, co2_kg: {{ $sum: "$transport.co2_estime_kg" }},
             livrees: {{ $sum: {{ $cond: [{{ $eq: ["$statut","LIVREE"] }}, 1, 0] }} }},
             a_l_heure: {{ $sum: {{ $cond: [{{ $eq: ["$livraison.a_l_heure", true] }}, 1, 0] }} }} }} }},
 {{ $sort: {{ co2_kg: -1 }} }} ])</pre>
<h2>8.2 Cypher : 12 requêtes {E}</h2>
{table(["Id", "Objectif", "Lignes", "ms"], cy_rows)}
<pre>// C10 : simulation de fermeture d'un site, avec un parcours de longueur variable et un filtre sur le chemin
MATCH (f:Fournisseur {{site_id: $f}})
MATCH p = (f)-[:ROUTE_VERS*1..6]->(c:Client)
WHERE none(n IN nodes(p) WHERE n.site_id = $ferme)
RETURN count(DISTINCT c) AS clients_atteignables_sans_site</pre>
<p>Les requêtes utilisent les clauses demandées par le sujet. MATCH et WHERE apparaissent partout ; OPTIONAL MATCH dans C3 et C6 ; WITH et COLLECT dans C4, C5 et C11 ;
UNWIND dans C9 ; les agrégations dans C3, C8 et C9. Les parcours de longueur variable sont dans C1 et C10, shortestPath dans C2, et les motifs cycliques ou à 4 nœuds dans C7, C11 et C12.
Le code complet se trouve dans <code>neo4j_db/queries.py</code>.</p>

<h1>9. Algorithmes de graphes (Python NetworkX)</h1>
<p>Le sous-graphe de transport (<code>:Site</code> et <code>ROUTE_VERS</code>) est chargé depuis Neo4j dans un <code>MultiDiGraph</code> NetworkX : {R['graphe']['noeuds']} nœuds et {R['graphe']['troncons']} tronçons.
Quand plusieurs modes relient les mêmes sites, on ne garde, pour chaque critère, que le tronçon le moins cher pour ce critère. On obtient ainsi un graphe orienté simple de 1 091 arcs.</p>
<h2>9.1 Dijkstra multicritère {E}</h2>
<p><b>Principe.</b> Dijkstra calcule le plus court chemin dans un graphe à poids positifs. La complexité est O((V+E) log V) avec un tas binaire.
L'algorithme est exécuté quatre fois, avec quatre poids différents : <code>cout_eur</code>, <code>duree_h</code>, <code>co2_kg</code>, puis un <b>score composite</b> {P} :</p>
<pre>score = w_coût · coût/μ_coût + w_délai · délai/μ_délai + w_CO2 · CO2/μ_CO2
μ (moyennes par tronçon) : coût = {fr(R['moyennes_normalisation']['cout_eur'])} €, délai = {fr(R['moyennes_normalisation']['duree_h'])} h, CO2 = {fr(R['moyennes_normalisation']['co2_kg'])} kg ; poids réglables dans l'interface</pre>
<h3>Résultats réels : FOU-001 (fournisseur près de Strasbourg) vers CLI-100 (client à Poitiers)</h3>
{table(["Critère optimisé", "Coût (€)", "Délai (h)", "CO2 (kg)", "Sauts", "Modes", "Validé par Bellman-Ford"], dij_rows)}
<div class="box"><b>Interprétation.</b> L'itinéraire le moins émetteur produit {fr(dij['co2_kg']['co2_kg'],0)} kg de CO2, soit {fr((1-dij['co2_kg']['co2_kg']/dij['duree_h']['co2_kg'])*100,0)} % de moins que l'itinéraire le plus rapide.
En contrepartie, il est {fr(dij['co2_kg']['duree_h']/dij['duree_h']['duree_h'],1)} fois plus long, car il passe par le rail et le maritime.
Le score composite trouve un compromis : {fr(dij['score']['duree_h'],1)} h et {fr(dij['score']['co2_kg'],0)} kg.
Le chemin qui minimise le nombre de sauts (BFS, équivalent du <code>shortestPath</code> de Cypher) est {fr(dij['sauts_bfs']['co2_kg']/dij['co2_kg']['co2_kg'],1)} fois plus émetteur que l'optimum CO2.
<b>Compter les sauts ne suffit donc pas : il faut un plus court chemin pondéré.</b></div>
<figure>{img(OUT / 'figures' / 'carte_dijkstra.png', '82%')}<figcaption>Figure 1 : réseau GreenChain et itinéraires de Dijkstra (coût, délai, CO2). La taille des nœuds est proportionnelle à leur betweenness.</figcaption></figure>
<h2>9.2 Yen : k plus courts chemins (complément) {P}</h2>
<p>La fonction <code>nx.shortest_simple_paths</code> implémente l'algorithme de Yen. Elle fournit des itinéraires de secours classés selon le score composite, utiles si un tronçon est saturé.</p>
{table(["#", "Coût (€)", "Délai (h)", "CO2 (kg)", "Via"], yen_rows)}
<figure>{img(OUT / 'figures' / 'compromis_cout_co2.png', '70%')}<figcaption>Figure 2 : arbitrage coût / CO2 entre les optimums mono-critère (étoiles) et les alternatives de Yen.</figcaption></figure>
<h2>9.3 Betweenness Centrality {E}</h2>
<p><b>Principe.</b> La betweenness d'un nœud v vaut C<sub>B</sub>(v) = Σ σ<sub>st</sub>(v) / σ<sub>st</sub>, pour toutes les paires s ≠ v ≠ t.
C'est la proportion des plus courts chemins entre deux sites qui passent par v. NetworkX utilise l'algorithme de Brandes, en O(V·E + V² log V) sur un graphe pondéré.
Ici, les chemins sont pondérés par le <b>délai</b> et les valeurs sont normalisées.
Une forte betweenness signale un <b>point de passage obligé</b>, donc une plateforme critique.</p>
{table(["Site", "Type", "Ville", "Betweenness", "Centralité de degré", "Rang en degré"], bc_rows)}
<figure>{img(OUT / 'figures' / 'betweenness_top10.png', '78%')}<figcaption>Figure 3 : les 10 sites les plus critiques (betweenness) et leur rang en degré.</figcaption></figure>
<div class="box"><b>Comparaison des approches.</b> La corrélation de Spearman entre betweenness et degré n'est que de <b>{fr(cent['spearman_betweenness_degre'],3)}</b>, et seuls {cent['recouvrement_top10']} sites sur 10 sont communs aux deux classements.
PLT-001 (Paris), 2e en betweenness, n'est que 62e en degré : ce site est un pont entre les sous-réseaux, sans être très connecté.
La version approchée (échantillon de k = 100 sources) retrouve {cent['approximation_k100']['recouvrement_top10']} sites sur 10 en {cent['approximation_k100']['temps_approx_ms']} ms, contre {cent['approximation_k100']['temps_exact_ms']} ms pour le calcul exact. C'est la piste à suivre pour un réseau plus grand.</div>
<h2>9.4 Simulation fictive de rupture {E}</h2>
<p>Le protocole est le suivant. On tire 300 paires fournisseur → client (graine fixe) et on calcule leur délai optimal avec Dijkstra.
On retire ensuite un site du graphe et on recalcule. On compte alors les itinéraires <i>dégradés</i> (plus longs) et <i>coupés</i> (plus de chemin).
Le site retiré est choisi de trois façons : par betweenness, par degré, ou au hasard.</p>
{table(["Stratégie", "Site fermé", "Type", "Itinéraires dégradés", "Itinéraires coupés", "Hausse moyenne du délai*", "Hausse maximale"], rup_rows)}
<p style="font-size:8pt">* moyenne calculée sur les seuls itinéraires dégradés.</p>
<figure>{img(OUT / 'figures' / 'simulation_rupture.png', '80%')}<figcaption>Figure 4 : impact de la fermeture fictive d'un site selon la façon de le choisir.</figcaption></figure>
<div class="box"><b>Validation.</b> Fermer le site de plus forte betweenness impacte {R['ruptures'][0]['paires_impactees']+R['ruptures'][0]['paires_coupees']} itinéraires.
C'est {fr((R['ruptures'][0]['paires_impactees']+R['ruptures'][0]['paires_coupees'])/(R['ruptures'][2]['paires_impactees']+R['ruptures'][2]['paires_coupees']),1)} fois plus que pour le site de plus fort degré, et nettement plus que pour un site pris au hasard.
La betweenness désigne donc bien les sites dont la défaillance est la plus coûteuse. Ces sites sont prioritaires pour les plans de continuité : stock tampon, plateforme de secours, contrats de transport alternatifs.</div>
<h2>9.5 Validation des résultats</h2>
{table(["Test", "Méthode", "Résultat"], [
 ["Optimalité de Dijkstra", "Comparaison avec Bellman-Ford sur chaque critère", "Longueurs identiques (4 / 4)"],
 ["Cohérence multicritère", "Chaque chemin est le meilleur pour son propre critère", "Vérifié (pytest)"],
 ["Dijkstra sur graphe jouet", "Chemin connu A→B→C→D", "Vérifié"],
 ["Betweenness sur graphe jouet", "Chemin A-B-C : seul B vaut 1", "Vérifié"],
 ["Yen", "Chemins distincts et triés", "Vérifié"],
 ["Pertinence de la betweenness", "Le hub le plus central impacte plus d'itinéraires qu'un hub peu central", "Vérifié"],
])}

<h1>10. Besoins fonctionnels et non fonctionnels</h1>
<h2>10.1 Besoins fonctionnels</h2>
{table(["Id", "Besoin", "Priorité", "Composants"], [
 ["BF-01", "Importer et valider les données JSON dans MongoDB", "Must", "load_mongo.py, $jsonSchema"],
 ["BF-02", "Synchroniser le réseau vers Neo4j sans doublons", "Must", "sync_mongo_to_neo4j.py (MERGE)"],
 ["BF-03", "Calculer l'itinéraire optimal selon le coût, le délai, le CO2 ou un score composite", "Must", "Dijkstra (NetworkX)"],
 ["BF-04", "Régler les poids du score composite", "Should", "Curseurs Streamlit"],
 ["BF-05", "Proposer k itinéraires alternatifs", "Should", "Yen"],
 ["BF-06", "Classer les sites critiques", "Must", "Betweenness centrality"],
 ["BF-07", "Simuler la fermeture d'un site et visualiser le contournement", "Must", "simulate_rupture, carte"],
 ["BF-08", "Consulter les indicateurs métier (CA, CO2, statuts, incidents)", "Must", "Agrégations MongoDB"],
 ["BF-09", "Exécuter les requêtes documentées depuis l'interface", "Should", "Pages MongoDB et Cypher"],
 ["BF-10", "Mesurer explain et PROFILE avant et après index", "Must", "Boutons de mesure"],
 ["BF-11", "Détecter les risques : stocks sous le seuil, fournisseurs uniques, clients mono-desservis", "Should", "Q2, P5, C4, C5, C6"],
 ["BF-12", "Exporter les résultats (JSON, figures)", "Could", "Dossier outputs/"],
])}
<h2>10.2 Besoins non fonctionnels</h2>
{table(["Id", "Catégorie", "Exigence", "Mesure"], [
 ["BNF-01", "Performance", "Dijkstra en moins de 1 s ; betweenness exacte en moins de 5 s sur le jeu de données", "Environ 2 ms par Dijkstra ; 88 ms pour la betweenness"],
 ["BNF-02", "Performance", "Les requêtes ciblées utilisent un index", "IXSCAN et NodeIndexSeek vérifiés"],
 ["BNF-03", "Intégrité", "Aucun doublon ; identifiants uniques", "Index uniques et contraintes"],
 ["BNF-04", "Reproductibilité", "Données et résultats identiques d'une exécution à l'autre", "Graine 42"],
 ["BNF-05", "Portabilité", "Démarrage en une commande", "docker compose up"],
 ["BNF-06", "Robustesse", "L'application reste utilisable si une base est indisponible", "Repli Neo4j → MongoDB → JSON"],
 ["BNF-07", "Maintenabilité", "Code modulaire, documenté et testé", "6 tests pytest, README"],
 ["BNF-08", "Sécurité", "Identifiants hors du code ; aucune donnée personnelle réelle", "Variables d'environnement ; données fictives"],
 ["BNF-09", "Explicabilité", "Chaque recommandation affiche son chemin, ses modes et ses 3 critères", "Tableaux et cartes"],
 ["BNF-10", "Ergonomie", "Interface en français, prise en main en moins de 5 minutes", "6 pages, navigation latérale"],
])}

<h1>11. Architecture technique</h1>
<div class="arch">
 <div class="layer"><h4>1. Données</h4>Générateur Python<br>data/json/*.json<br>(7 fichiers, 3 709 documents)</div>
 <div class="arrow">➜</div>
 <div class="layer"><h4>2. MongoDB 7</h4>7 collections<br>$jsonSchema strict<br>16 index (9 uniques)<br>Source de vérité métier</div>
 <div class="arrow">➜</div>
 <div class="layer"><h4>3. Neo4j 5</h4>Synchronisation MERGE<br>504 nœuds, 5 939 relations<br>Contraintes et index<br>12 requêtes Cypher</div>
 <div class="arrow">➜</div>
 <div class="layer"><h4>4. Analytics</h4>NetworkX<br>Dijkstra, Yen<br>Betweenness<br>Simulation de rupture</div>
 <div class="arrow">➜</div>
 <div class="layer"><h4>5. Présentation</h4>Streamlit (6 pages)<br>Matplotlib<br>http://localhost:8501</div>
</div>
<h2>11.1 Choix technologiques</h2>
{table(["Composant", "Technologie", "Justification"], [
 ["Base documents", "MongoDB 7 (pymongo)", "Imposé par le sujet ; schéma souple validé"],
 ["Base graphe", "Neo4j 5 Community (driver officiel)", "Imposé par le sujet ; Cypher"],
 ["Algorithmes", "NetworkX 3", "Autorisé par le sujet (« Python ou GDS ») ; ne nécessite pas de plugin ; testable hors ligne"],
 ["Interface", "Streamlit", "Tableau de bord Python rapide à développer"],
 ["Visualisation", "Matplotlib", "Cartes du réseau et graphiques"],
 ["Déploiement", "Docker Compose (3 services : mongo, neo4j, app)", "Environnement identique chez tous les membres et le jury"],
 ["Tests", "pytest", "Validation automatique des algorithmes"],
])}
<h2>11.2 Arborescence du dépôt</h2>
<pre>greenchain/
├── config.py                         paramètres (variables d'environnement)
├── data/generate_data.py             générateur → data/json/*.json
├── mongo/schemas.py | load_mongo.py | queries.py
├── neo4j_db/sync_mongo_to_neo4j.py | queries.py
├── analytics/graph_algorithms.py     Dijkstra, Yen, betweenness, rupture, figures
├── app/dashboard.py                  Streamlit
├── scripts/run_all.py                pipeline complet
├── tests/test_algorithms.py
├── outputs/                          JSON de résultats, figures, captures
├── Dockerfile | docker-compose.yml | requirements.txt | README.md
└── docs/Cahier_des_charges_GreenChain.pdf</pre>
<h2>11.3 Déploiement Docker</h2>
<pre>docker compose up --build
#  mongo  : mongo:7            port 27017   (healthcheck ping)
#  neo4j  : neo4j:5-community  ports 7474/7687 (NEO4J_AUTH=neo4j/greenchain123)
#  app    : python:3.12-slim   port 8501 → lance scripts/run_all.py puis Streamlit</pre>

<h1>12. Maquettes de l'interface (captures de l'application réelle)</h1>
<p>Les captures suivantes ont été prises sur l'application en fonctionnement, connectée aux deux bases.</p>
{shots_html}

<h1>13. Tests de performance : explain et PROFILE {E}</h1>
<h2>13.1 MongoDB : explain("executionStats")</h2>
<p>Requête testée : <code>{html.escape(MEX['requete'])}</code>. L'index ajouté est l'index composé <code>{{client_id:1, statut:1, date_commande:-1}}</code>. Il suit la règle ESR : d'abord l'égalité, puis le tri, puis l'intervalle.</p>
{table(["Mesure", "Avant l'index", "Après l'index"], [
 ["Plan gagnant", ex_avant["plan"], ex_apres["plan"]],
 ["Documents examinés", ex_avant["docsExamined"], ex_apres["docsExamined"]],
 ["Clés d'index examinées", ex_avant["keysExamined"], ex_apres["keysExamined"]],
 ["Documents retournés", ex_avant["nReturned"], ex_apres["nReturned"]],
])}
<p>Sans index, MongoDB parcourt toute la collection (COLLSCAN) puis trie en mémoire (SORT). Avec l'index, il lit directement les entrées utiles (IXSCAN), déjà triées : l'étape SORT disparaît.</p>
<h2>13.2 Neo4j : PROFILE</h2>
<p>Requête testée : <code>{html.escape(NPR['requete'])}</code>. L'index ajouté porte sur <code>:Client(ville)</code>.</p>
{table(["Mesure", "Avant l'index", "Après l'index"], [
 ["Opérateurs", " → ".join(reversed(np_avant["operateurs"])), " → ".join(reversed(np_apres["operateurs"]))],
 ["db hits (total)", np_avant["db_hits"], np_apres["db_hits"]],
])}
<p>Le nombre d'accès à la base est divisé par {np_avant['db_hits']//max(np_apres['db_hits'],1)}. Le volume est faible ici, mais le gain augmente avec la taille du réseau.</p>

<h1>14. Plan de réalisation</h1>
{table(["Phase", "Semaine", "Tâches", "Livrable intermédiaire"], [
 ["1. Cadrage", "S1", "Analyse du sujet, choix de GreenChain, matrice de justification des modèles, hypothèses", "Cahier des charges v0.1"],
 ["2. Modélisation", "S2", "Modèles MongoDB ($jsonSchema, index) et Neo4j (labels, relations, contraintes)", "Schémas validés"],
 ["3. Données", "S2–S3", "Générateur synthétique, import MongoDB, contrôle des volumes", "3 709 documents"],
 ["4. Synchronisation", "S3", "Script MERGE rejouable, tests d'idempotence", "504 nœuds, 5 939 relations"],
 ["5. Requêtes", "S4", "10 requêtes MongoDB, 12 requêtes Cypher, documentation", "Fichiers de requêtes"],
 ["6. Algorithmes", "S5", "Dijkstra multicritère, Yen, betweenness, simulation de rupture, validation", "Résultats et figures"],
 ["7. Performance", "S5", "Mesures explain et PROFILE avant et après index", "Rapport de performance"],
 ["8. Interface", "S6", "Tableau de bord Streamlit (6 pages), Docker Compose", "Application déployable"],
 ["9. Recette", "S7", "Tests pytest, analyse critique, README, support de présentation", "Dossier final"],
 ["10. Soutenance", "S8", "Démonstration en direct et questions", "Présentation"],
])}
<p>Répartition proposée pour une équipe de 3 à 4 personnes {P} : un responsable MongoDB (requêtes et agrégations), un responsable Neo4j (synchronisation et Cypher),
un responsable des algorithmes (NetworkX et validation) et un responsable de l'interface et du déploiement (Streamlit et Docker). La rédaction est partagée.</p>

<h1>15. Livrables et critères d'acceptation</h1>
<h2>15.1 Livrables (section 5 du sujet) {E}</h2>
{table(["Livrable", "Contenu", "Emplacement"], [
 ["Présentation", "Cahier des charges (ce document) et support de soutenance", "docs/"],
 ["Modèles documents et graphe", "§5 et §6, mongo/schemas.py, contraintes dans la synchronisation", "docs/, mongo/, neo4j_db/"],
 ["Jeux de données", "7 fichiers JSON et leur générateur", "data/"],
 ["Scripts MongoDB et Cypher", "Import, requêtes, explain, synchronisation, PROFILE", "mongo/, neo4j_db/"],
 ["Code Python", "Algorithmes, tableau de bord, pipeline, tests", "analytics/, app/, scripts/, tests/"],
 ["README.md", "Installation et exécution (Docker et local)", "racine"],
 ["Support de présentation", "Diaporama de soutenance construit à partir de ce document", "docs/ (à produire)"],
])}
<h2>15.2 Critères d'acceptation</h2>
{table(["Id", "Critère", "Méthode de vérification", "État"], [
 ["CA-01", "Au moins 4 collections, chacune avec un $jsonSchema", "db.getCollectionInfos()", "✔ 7"],
 ["CA-02", "Au moins 1 000 documents, 500 nœuds et 1 500 relations", "Comptages en sortie de run_all.py", "✔ 3 709 / 504 / 5 939"],
 ["CA-03", "Au moins 5 labels et 5 types de relations", "Requêtes labels() et type()", "✔ 9 / 7"],
 ["CA-04", "Synchronisation rejouable sans doublons", "Deux exécutions donnent des volumes identiques", "✔"],
 ["CA-05", "Au moins 8 requêtes MongoDB, dont 3 agrégations", "mongo/queries.py", "✔ 10 / 5"],
 ["CA-06", "Au moins 10 requêtes Cypher, dont des parcours variables", "neo4j_db/queries.py", "✔ 12"],
 ["CA-07", "Dijkstra et betweenness exécutés en NetworkX sur les données du projet", "analytics/graph_algorithms.py", "✔"],
 ["CA-08", "Résultats des algorithmes validés", "pytest et Bellman-Ford", "✔ 6 / 6"],
 ["CA-09", "explain et PROFILE avant et après index", "outputs/*_explain.json, *_profile.json", "✔"],
 ["CA-10", "Application Python connectée aux deux bases, avec tableau de bord", "Indicateurs de connexion dans le tableau de bord", "✔"],
 ["CA-11", "Démarrage par Docker Compose", "docker compose up", "À valider sur le poste du jury"],
 ["CA-12", "Limites analysées", "§16", "✔"],
])}

<h1>16. Limites, risques et évolutions</h1>
<h2>16.1 Limites</h2>
<ul>
<li><b>Données synthétiques</b> : les valeurs absolues n'ont pas de portée réelle. Seuls la méthode et les ordres de grandeur relatifs sont pertinents.</li>
<li><b>Modèle statique</b> : il ne tient compte ni de la capacité des tronçons, ni des horaires, ni de la congestion, ni des coûts de transbordement fins.</li>
<li><b>Score composite</b> : le résultat dépend des poids choisis. Il ne représente qu'un point du front de Pareto, que Yen permet d'approcher sans le calculer exactement.</li>
<li><b>Betweenness</b> : elle suppose que les flux suivent les plus courts chemins et que toutes les paires ont la même importance. Elle ne pondère pas par les volumes de commandes réels.</li>
<li><b>Facteurs d'émission simplifiés</b> : ils ne tiennent pas compte du taux de remplissage, des retours à vide ou du type de motorisation.</li>
</ul>
<h2>16.2 Risques projet</h2>
{table(["Risque", "Impact", "Mitigation"], [
 ["Incompatibilité des versions Neo4j ou MongoDB", "Moyen", "Images Docker figées (mongo:7, neo4j:5)"],
 ["Temps de calcul sur un grand réseau", "Moyen", "Betweenness approchée (k), Neo4j GDS"],
 ["Désynchronisation entre MongoDB et Neo4j", "Fort", "Script MERGE rejouable ; MongoDB comme source de vérité"],
 ["Données non représentatives", "Moyen", "Hypothèses documentées ; remplacement par des données ouvertes"],
])}
<h2>16.3 Évolutions (bonus)</h2>
<ul>
<li>API REST (FastAPI) exposant <code>/itineraire</code>, <code>/centralite</code> et <code>/rupture</code>.</li>
<li>Comparaison avec Neo4j GDS (<code>gds.shortestPath.dijkstra</code>, <code>gds.betweenness</code>).</li>
<li>Optimisation multi-objectif exacte (front de Pareto) et prise en compte des capacités (flot à coût minimal).</li>
<li>Prévision de la demande par machine learning pour pondérer la betweenness par les flux attendus.</li>
<li>Carte interactive (pydeck ou folium).</li>
</ul>
</body></html>"""

html_path = ROOT / "docs" / "cahier_des_charges.html"
html_path.write_text(HTML, encoding="utf-8")
pdf_path = ROOT / "docs" / "Cahier_des_charges_GreenChain.pdf"
from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    pg = b.new_page()
    pg.goto(html_path.as_uri())
    pg.pdf(path=str(pdf_path), format="A4", print_background=True, display_header_footer=True,
           header_template="<span></span>",
           footer_template='<div style="font-size:7pt;width:100%;text-align:center;color:#888">GreenChain — Cahier des charges — page <span class="pageNumber"></span> / <span class="totalPages"></span></div>',
           margin={"top": "16mm", "bottom": "16mm", "left": "15mm", "right": "15mm"})
    b.close()
print("PDF :", pdf_path)
