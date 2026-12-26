"""
Algorithmes de graphes de GreenChain avec NetworkX.

1. Dijkstra multicritère (coût €, délai h, CO2 kg, score composite pondéré)
2. Yen (k plus courts chemins simples) pour proposer des itinéraires alternatifs
3. Betweenness centrality (pondérée par le délai) pour repérer les sites critiques,
   comparée à la centralité de degré
4. Simulation (fictive) de rupture d'un site : impact sur les itinéraires optimaux

Source du graphe : Neo4j (par défaut), sinon MongoDB, sinon fichiers JSON.
Usage : python analytics/graph_algorithms.py [--source neo4j|mongo|json]
"""
import argparse
import json
import random
import statistics
import sys
import time
from itertools import islice
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import (DATA_DIR, MONGO_DB, MONGO_URI, NEO4J_PASSWORD, NEO4J_URI,  # noqa: E402
                    NEO4J_USER, OUTPUT_DIR, SEED)

# Les 3 critères qu'on peut optimiser. La clé ("cout_eur"...) est le nom de l'attribut
# stocké sur chaque tronçon ; la valeur est le libellé affiché.
CRITERES = {"cout_eur": "Coût (€)", "duree_h": "Délai (h)", "co2_kg": "CO2 (kg)"}


# ---------------------------------------------------------------------------
# Chargement
# ---------------------------------------------------------------------------
# Les 3 fonctions load_from_... renvoient la même chose, quelle que soit la source :
#   nodes = liste de sites   -> [{"id": "FOU-001", "type": "FOURNISSEUR", "ville": ..., "lat": ..., "lon": ...}, ...]
#   edges = liste de tronçons -> [{"origine": ..., "destination": ..., "mode": "RAIL", "cout_eur": ..., ...}, ...]

def load_from_neo4j():
    """Objectif : lire tous les sites et toutes les routes stockés dans Neo4j.

    Renvoie (nodes, edges) au format commun décrit ci-dessus.
    """
    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    with drv.session() as s:
        # Requête Cypher n°1 : tous les sites. Requête n°2 : toutes les routes (relations ROUTE_VERS).
        # .data() transforme le résultat en liste de dictionnaires Python.
        nodes = s.run("MATCH (n:Site) RETURN n.site_id AS id, n.type AS type, n.nom AS nom, n.ville AS ville, "
                      "n.lat AS lat, n.lon AS lon").data()
        edges = s.run("MATCH (a:Site)-[r:ROUTE_VERS]->(b:Site) RETURN a.site_id AS origine, b.site_id AS destination, "
                      "r.route_id AS route_id, r.mode AS mode, r.distance_km AS distance_km, r.duree_h AS duree_h, "
                      "r.cout_eur AS cout_eur, r.co2_kg AS co2_kg").data()
    drv.close()
    return nodes, edges


def _nodes_from_docs(sites, fours, clients):
    """Objectif : fusionner sites, fournisseurs et clients en une seule liste de nœuds au format commun."""
    # Dans MongoDB et le JSON, sites, fournisseurs et clients sont dans 3 collections différentes,
    # avec des noms de champs différents. On les convertit tous au même format de "nœud".
    nodes = [{"id": s["site_id"], "type": s["type"], "nom": s["nom"], "ville": s["ville"],
              "lat": s["coord"]["lat"], "lon": s["coord"]["lon"]} for s in sites]
    nodes += [{"id": f["fournisseur_id"], "type": "FOURNISSEUR", "nom": f["raison_sociale"], "ville": f["ville"],
               "lat": f["coord"]["lat"], "lon": f["coord"]["lon"]} for f in fours]
    nodes += [{"id": c["client_id"], "type": "CLIENT", "nom": c["nom"], "ville": c["ville"],
               "lat": c["coord"]["lat"], "lon": c["coord"]["lon"]} for c in clients]
    return nodes


def load_from_mongo():
    """Objectif : lire les sites, fournisseurs, clients et routes actives depuis MongoDB.

    Renvoie (nodes, edges) au format commun.
    """
    from pymongo import MongoClient
    db = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)[MONGO_DB]
    nodes = _nodes_from_docs(list(db.sites.find()), list(db.fournisseurs.find()), list(db.clients.find()))
    # On ne garde que les routes actives ; {"_id": 0} retire l'identifiant interne de MongoDB.
    return nodes, list(db.routes.find({"actif": True}, {"_id": 0}))


def load_from_json():
    """Objectif : lire les données depuis les fichiers JSON locaux (solution de secours sans base de données).

    Renvoie (nodes, edges) au format commun, en ne gardant que les routes actives.
    """
    def rd(n):
        """Objectif : charger un fichier JSON du dossier de données à partir de son nom."""
        # Lit le fichier data/json/<n>.json et le transforme en liste Python.
        return json.loads((DATA_DIR / f"{n}.json").read_text(encoding="utf-8"))
    return _nodes_from_docs(rd("sites"), rd("fournisseurs"), rd("clients")), [r for r in rd("routes") if r["actif"]]


def load(source="auto"):
    """Objectif : charger les données depuis la première source disponible (Neo4j, MongoDB ou JSON).

    Renvoie (nodes, edges, nom_de_la_source_utilisée) ; lève une erreur si aucune source ne répond.
    """
    # Ordre d'essai des sources. En mode "auto" : Neo4j d'abord, puis MongoDB, puis les fichiers JSON.
    order = {"auto": ["neo4j", "mongo", "json"], "neo4j": ["neo4j"], "mongo": ["mongo"], "json": ["json"]}[source]
    for src in order:
        try:
            # On choisit la fonction de chargement dans un dictionnaire, puis on l'appelle avec ().
            # Ex. : si src == "mongo", cette ligne revient à écrire  nodes, edges = load_from_mongo()
            nodes, edges = {"neo4j": load_from_neo4j, "mongo": load_from_mongo, "json": load_from_json}[src]()
            return nodes, edges, src
        except Exception as e:  # noqa: BLE001
            # La base ne répond pas : on affiche un message et on passe à la source suivante.
            print(f"[info] source {src} indisponible : {type(e).__name__}")
    raise RuntimeError("Aucune source de données disponible")


def build_multigraph(nodes, edges):
    """Objectif : construire le graphe NetworkX du réseau logistique (sites = nœuds, tronçons = arcs).

    Plusieurs tronçons (modes de transport) peuvent relier les deux mêmes sites.
    """
    # MultiDiGraph = graphe orienté (A -> B n'est pas B -> A) qui accepte PLUSIEURS tronçons
    # entre deux mêmes sites (ex. Lyon -> Paris par la route ET par le rail).
    G = nx.MultiDiGraph()
    for n in nodes:
        # **n copie tous les champs du dictionnaire (type, ville, lat, lon...) comme attributs du nœud.
        G.add_node(n["id"], **n)
    for e in edges:
        # key=route_id distingue les tronçons parallèles ; **e copie cout_eur, duree_h, co2_kg, mode...
        G.add_edge(e["origine"], e["destination"], key=e.get("route_id"), **e)
    return G


def add_composite_weight(G, w_cout=1 / 3, w_duree=1 / 3, w_co2=1 / 3):
    """Objectif : ajouter à chaque tronçon un attribut "score" qui combine coût, délai et CO2.

    Score composite = somme pondérée des critères normalisés par leur moyenne (sans unité).
    Renvoie les moyennes utilisées pour la normalisation.
    """
    # On ne peut pas additionner des euros, des heures et des kilos. On divise donc chaque critère
    # par sa moyenne sur tout le réseau : un tronçon "dans la moyenne" vaut 1 pour chaque critère.
    # Note : "for *_, d in G.edges(data=True)" parcourt les tronçons et ne garde que leurs attributs d
    # (*_ ignore l'origine, la destination et la clé).
    moy = {c: statistics.mean(d[c] for *_, d in G.edges(data=True)) for c in CRITERES}
    for *_, d in G.edges(data=True):
        # score = 1/3 x coût normalisé + 1/3 x délai normalisé + 1/3 x CO2 normalisé (avec les poids par défaut)
        d["score"] = w_cout * d["cout_eur"] / moy["cout_eur"] + w_duree * d["duree_h"] / moy["duree_h"] \
            + w_co2 * d["co2_kg"] / moy["co2_kg"]
    return moy


def collapse(G, weight):
    """Objectif : simplifier le multigraphe pour pouvoir y lancer les algorithmes de plus court chemin.

    Graphe simple orienté : pour chaque couple (a, b), on garde le tronçon (mode) qui minimise `weight`.
    """
    # Dijkstra de NetworkX travaille sur un graphe simple (une seule flèche entre deux sites).
    # On construit donc H en ne gardant, pour chaque paire (a, b), que le tronçon le meilleur
    # pour le critère demandé : le moins cher si weight == "cout_eur", le plus rapide si "duree_h", etc.
    H = nx.DiGraph()
    H.add_nodes_from(G.nodes(data=True))
    for a, b, d in G.edges(data=True):
        # On ajoute le tronçon s'il n'y en a pas encore entre a et b, ou s'il est meilleur que celui déjà gardé.
        if not H.has_edge(a, b) or d[weight] < H[a][b][weight]:
            H.add_edge(a, b, **d)
    return H


# ---------------------------------------------------------------------------
# 1. Dijkstra
# ---------------------------------------------------------------------------
def path_summary(H, path):
    """Objectif : résumer un itinéraire (nombre d'étapes, modes, coût, délai, CO2 et distance totaux)."""
    # path est une liste de sites, ex. ["FOU-001", "PLT-004", "CLI-100"].
    # zip(path, path[1:]) donne les étapes consécutives : ("FOU-001", "PLT-004"), ("PLT-004", "CLI-100").
    # legs = les attributs de chaque tronçon parcouru.
    legs = [H[a][b] for a, b in zip(path, path[1:])]
    # On additionne coût, délai, CO2 et distance de tous les tronçons du chemin.
    return {"chemin": path, "sauts": len(legs), "modes": [l["mode"] for l in legs],
            "cout_eur": round(sum(l["cout_eur"] for l in legs), 2),
            "duree_h": round(sum(l["duree_h"] for l in legs), 2),
            "co2_kg": round(sum(l["co2_kg"] for l in legs), 2),
            "distance_km": round(sum(l["distance_km"] for l in legs), 1)}


def dijkstra_multicritere(G, src, dst):
    """Objectif : trouver le meilleur itinéraire entre src et dst pour chaque critère (coût, délai, CO2, score).

    Chaque résultat est vérifié par Bellman-Ford et comparé au chemin le plus court en nombre d'étapes (BFS).
    """
    # Lance Dijkstra 4 fois (coût, délai, CO2, score composite) entre src et dst.
    # Résultat : un dictionnaire {critère: résumé du meilleur chemin pour ce critère}.
    res = {}
    for w in list(CRITERES) + ["score"]:   # w vaut "cout_eur", puis "duree_h", "co2_kg", "score"
        H = collapse(G, w)
        t0 = time.perf_counter()   # chronomètre : on mesure le temps de calcul
        # Dijkstra : renvoie la longueur totale (somme des poids w) et la liste des sites du chemin.
        length, path = nx.single_source_dijkstra(H, src, dst, weight=w)
        ms = (time.perf_counter() - t0) * 1000   # durée en millisecondes
        s = path_summary(H, path)
        s["valeur_optimisee"] = round(length, 3)
        s["temps_calcul_ms"] = round(ms, 2)
        # Validation croisée : Bellman-Ford doit donner exactement la même longueur
        s["validation_bellman_ford"] = abs(nx.bellman_ford_path_length(H, src, dst, weight=w) - length) < 1e-6
        res[w] = s
    # Comparaison : plus court chemin en nombre de sauts (BFS, équivalent du shortestPath Cypher)
    H = collapse(G, "duree_h")
    res["sauts_bfs"] = path_summary(H, nx.shortest_path(H, src, dst))
    return res


# ---------------------------------------------------------------------------
# 2. Yen : k plus courts chemins
# ---------------------------------------------------------------------------
def yen_alternatives(G, src, dst, weight="score", k=5):
    """Objectif : proposer les k meilleurs itinéraires différents entre src et dst (algorithme de Yen).

    Utile pour offrir des alternatives si l'itinéraire optimal n'est pas utilisable.
    """
    H = collapse(G, weight)
    # nx.shortest_simple_paths = algorithme de Yen. Il produit les chemins un par un,
    # du meilleur au moins bon (c'est un "générateur", potentiellement très long).
    # islice(..., k) n'en prend que les k premiers ; path_summary résume chacun.
    return [path_summary(H, p) for p in islice(nx.shortest_simple_paths(H, src, dst, weight=weight), k)]


# ---------------------------------------------------------------------------
# 3. Betweenness centrality
# ---------------------------------------------------------------------------
def centralites(G, top=10):
    """Objectif : repérer les sites critiques du réseau (ceux par lesquels passent beaucoup d'itinéraires).

    Calcule la betweenness centrality (exacte et approchée) et la compare à la centralité de degré
    (recouvrement des top 10 et corrélation de Spearman).
    """
    H = collapse(G, "duree_h")
    # Betweenness exacte : pour chaque site, part des plus courts chemins (en délai) qui passent par lui.
    # bc est un dictionnaire {site_id: valeur entre 0 et 1}.
    t0 = time.perf_counter()
    bc = nx.betweenness_centrality(H, weight="duree_h", normalized=True)
    t_exact = (time.perf_counter() - t0) * 1000
    # Version approchée : ne part que de 100 sites tirés au hasard (k=100). Plus rapide, presque aussi juste.
    t0 = time.perf_counter()
    bc_approx = nx.betweenness_centrality(H, k=100, weight="duree_h", normalized=True, seed=SEED)
    t_approx = (time.perf_counter() - t0) * 1000
    # Centralité de degré : nombre de tronçons reliés au site, divisé par le nombre de sites. Sert de comparaison.
    deg = nx.degree_centrality(H)
    # rank = identifiants des sites triés de la plus forte à la plus faible betweenness.
    # (key=bc.get : on trie selon la valeur dans bc ; reverse=True : ordre décroissant)
    rank = sorted(bc, key=bc.get, reverse=True)
    # Pour les 10 premiers sites : leurs infos + leur position dans le classement par degré (rang_degre).
    top_bc = [{"site_id": n, "type": H.nodes[n].get("type"), "ville": H.nodes[n].get("ville"),
               "betweenness": round(bc[n], 4), "degre": round(deg[n], 4),
               "rang_degre": sorted(deg, key=deg.get, reverse=True).index(n) + 1} for n in rank[:top]]
    top_deg = sorted(deg, key=deg.get, reverse=True)[:top]

    def spearman(x, y):
        """Objectif : mesurer à quel point deux classements de sites se ressemblent."""
        # Corrélation de Spearman : compare deux CLASSEMENTS. 1 = même ordre, 0 = aucun lien, -1 = ordre inverse.
        # rx et ry donnent la position (rang) de chaque site dans chaque classement ;
        # puis formule classique : 1 - 6 x somme(écart de rang au carré) / (n x (n² - 1)).
        keys = list(x)
        rx = {k: i for i, k in enumerate(sorted(keys, key=x.get))}
        ry = {k: i for i, k in enumerate(sorted(keys, key=y.get))}
        n = len(keys)
        return 1 - 6 * sum((rx[k] - ry[k]) ** 2 for k in keys) / (n * (n * n - 1))

    # recouvrement_top10 : nombre de sites présents dans les DEUX top 10 (set(...) & set(...) = intersection).
    # Les clés qui commencent par "_" (valeurs brutes) servent aux graphiques, pas à l'affichage.
    return {"top_betweenness": top_bc,
            "top_degre": [{"site_id": n, "degre": round(deg[n], 4), "betweenness": round(bc[n], 4)} for n in top_deg],
            "recouvrement_top10": len(set(rank[:top]) & set(top_deg)),
            "spearman_betweenness_degre": round(spearman(bc, deg), 3),
            "approximation_k100": {"temps_exact_ms": round(t_exact), "temps_approx_ms": round(t_approx),
                                   "recouvrement_top10": len(set(rank[:top]) & set(sorted(bc_approx, key=bc_approx.get, reverse=True)[:top]))},
            "_bc": bc, "_deg": deg}


# ---------------------------------------------------------------------------
# 4. Simulation de rupture (fictive)
# ---------------------------------------------------------------------------
def od_pairs(G, n=300):
    """Objectif : générer un échantillon reproductible de n trajets (fournisseur -> client) pour les simulations."""
    # Tire n paires (fournisseur, client) au hasard. La graine SEED rend le tirage identique à chaque fois.
    rng = random.Random(SEED)
    fours = [x for x, d in G.nodes(data=True) if d.get("type") == "FOURNISSEUR"]
    clients = [x for x, d in G.nodes(data=True) if d.get("type") == "CLIENT"]
    return [(rng.choice(fours), rng.choice(clients)) for _ in range(n)]


def simulate_rupture(G, site, pairs, weight="duree_h"):
    """Objectif : mesurer l'impact de la fermeture d'un site sur les trajets fournisseur -> client.

    Compte les trajets rallongés ("impactés") et ceux devenus impossibles ("coupés"),
    et calcule la hausse moyenne et maximale du délai.
    """
    H = collapse(G, weight)    # réseau normal
    H2 = H.copy()
    H2.remove_node(site)       # même réseau, mais avec le site fermé (supprimé avec tous ses tronçons)
    # hausse = liste des % d'augmentation du délai ; coupes / impactes = compteurs.
    hausse, coupes, impactes = [], 0, 0
    for s, t in pairs:         # s = fournisseur (source), t = client (target)
        try:
            base = nx.dijkstra_path_length(H, s, t, weight=weight)   # délai AVANT fermeture
        except nx.NetworkXNoPath:
            continue           # déjà aucun chemin avant la fermeture : paire ignorée
        try:
            after = nx.dijkstra_path_length(H2, s, t, weight=weight)  # délai APRÈS fermeture
            # 1e-9 = petite marge pour ignorer les erreurs d'arrondi des nombres à virgule.
            if after > base + 1e-9:
                impactes += 1  # le chemin existe encore, mais il est plus long : itinéraire "dégradé"
                hausse.append((after - base) / base * 100)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            # Plus aucun chemin (ou le site fermé était lui-même l'origine/la destination) : itinéraire "coupé".
            coupes += 1
    return {"site_ferme": site, "type": G.nodes[site].get("type"), "paires_testees": len(pairs),
            "paires_impactees": impactes, "paires_coupees": coupes,
            "hausse_moyenne_pct": round(statistics.mean(hausse), 1) if hausse else 0.0,
            "hausse_max_pct": round(max(hausse), 1) if hausse else 0.0}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def figures(G, dij, yen, cent, ruptures, fig_dir, src, dst):
    """Objectif : produire les 4 graphiques PNG qui illustrent les résultats dans fig_dir.

    Carte des itinéraires Dijkstra, top 10 betweenness, compromis coût/CO2 (Yen), impact des ruptures.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir.mkdir(parents=True, exist_ok=True)
    colors = {"FOURNISSEUR": "#7b5ea7", "PORT": "#1f77b4", "ENTREPOT": "#2a9d8f", "PLATEFORME": "#e9c46a", "CLIENT": "#adb5bd"}
    pos = {n: (d["lon"], d["lat"]) for n, d in G.nodes(data=True)}
    H = collapse(G, "duree_h")
    bc = cent["_bc"]

    # Carte du réseau + itinéraires Dijkstra
    fig, ax = plt.subplots(figsize=(10, 9))
    nx.draw_networkx_edges(H, pos, ax=ax, edge_color="#d0d0d0", width=0.4, arrows=False)
    for t, c in colors.items():
        ns = [n for n, d in H.nodes(data=True) if d.get("type") == t]
        nx.draw_networkx_nodes(H, pos, nodelist=ns, node_color=c, ax=ax,
                               node_size=[20 + 1500 * bc.get(n, 0) for n in ns], label=t.capitalize())
    styles = {"cout_eur": ("#e76f51", "Dijkstra coût"), "duree_h": ("#264653", "Dijkstra délai"), "co2_kg": ("#2a9d8f", "Dijkstra CO2")}
    for w, (c, lab) in styles.items():
        p = dij[w]["chemin"]
        nx.draw_networkx_edges(H, pos, edgelist=list(zip(p, p[1:])), edge_color=c, width=2.6, ax=ax, arrows=True,
                               arrowsize=12, label=lab)
    nx.draw_networkx_labels(H, pos, labels={src: src, dst: dst}, font_size=9, font_weight="bold", ax=ax)
    ax.set_title(f"Réseau GreenChain et itinéraires optimaux {src} → {dst}\n(taille des nœuds ∝ betweenness centrality)")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend(loc="lower left", fontsize=8)
    ax.tick_params(left=True, bottom=True, labelleft=True, labelbottom=True)
    fig.tight_layout()
    fig.savefig(fig_dir / "carte_dijkstra.png", dpi=150)
    plt.close(fig)

    # Top betweenness vs degré
    top = cent["top_betweenness"]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    names = [f"{t['site_id']}\n{t['ville']}" for t in top]
    ax.bar(names, [t["betweenness"] for t in top], color=[colors.get(t["type"], "#888") for t in top])
    for i, t in enumerate(top):
        ax.text(i, t["betweenness"], f"deg #{t['rang_degre']}", ha="center", va="bottom", fontsize=7)
    ax.set_ylabel("Betweenness centrality (normalisée)")
    ax.set_title("Top 10 des sites critiques (betweenness pondérée par le délai)")
    plt.xticks(fontsize=7)
    fig.tight_layout()
    fig.savefig(fig_dir / "betweenness_top10.png", dpi=150)
    plt.close(fig)

    # Compromis Yen : coût vs CO2
    fig, ax = plt.subplots(figsize=(7, 4.8))
    for i, y in enumerate(yen, 1):
        ax.scatter(y["cout_eur"], y["co2_kg"], s=40 + 8 * y["duree_h"], color="#2a9d8f", alpha=0.7)
        ax.annotate(f"#{i} ({y['duree_h']:.0f} h)", (y["cout_eur"], y["co2_kg"]), fontsize=8, xytext=(4, 4), textcoords="offset points")
    for w, (c, lab) in styles.items():
        ax.scatter(dij[w]["cout_eur"], dij[w]["co2_kg"], marker="*", s=180, color=c, label=lab)
    ax.set_xlabel("Coût total (€)")
    ax.set_ylabel("CO2 total (kg)")
    ax.set_title("Arbitrage coût / CO2 : Dijkstra mono-critère et alternatives de Yen")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(fig_dir / "compromis_cout_co2.png", dpi=150)
    plt.close(fig)

    # Impact des ruptures
    fig, ax = plt.subplots(figsize=(9, 4.8))
    lab = [f"{r['site_ferme']}\n({r['strategie']})" for r in ruptures]
    ax.bar(lab, [r["paires_impactees"] + r["paires_coupees"] for r in ruptures], color="#e9c46a", label="Itinéraires dégradés ou coupés")
    ax2 = ax.twinx()
    ax2.plot(lab, [r["hausse_moyenne_pct"] for r in ruptures], "o-", color="#e76f51",
             label="Hausse moyenne du délai des itinéraires impactés (%)")
    ax.set_ylabel("Nb d'itinéraires impactés (sur 300)")
    ax2.set_ylabel("Hausse moyenne du délai (%)")
    ax.set_title("Simulation fictive de rupture : site choisi par betweenness vs degré vs hasard")
    plt.setp(ax.get_xticklabels(), fontsize=7)
    fig.tight_layout()
    fig.legend(loc="upper right", bbox_to_anchor=(0.9, 0.88), fontsize=8)
    fig.savefig(fig_dir / "simulation_rupture.png", dpi=150)
    plt.close(fig)


def main():
    """Objectif : enchaîner toutes les analyses et enregistrer les résultats (JSON + figures)."""
    # Point d'entrée quand on lance : python analytics/graph_algorithms.py
    # Étapes : 1) lire les options  2) construire le graphe  3) Dijkstra  4) Yen  5) centralité
    #          6) simulations de rupture  7) figures PNG + fichier JSON de résultats dans outputs/
    # C'est le meilleur endroit pour comprendre l'ordre dans lequel tout s'enchaîne.
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="auto", choices=["auto", "neo4j", "mongo", "json"])
    ap.add_argument("--src", default="FOU-001")
    ap.add_argument("--dst", default="CLI-100")
    args = ap.parse_args()

    nodes, edges, source = load(args.source)
    G = build_multigraph(nodes, edges)
    moy = add_composite_weight(G)
    print(f"Graphe chargé depuis {source} : {G.number_of_nodes()} nœuds, {G.number_of_edges()} tronçons "
          f"(graphe simple : {collapse(G, 'duree_h').number_of_edges()} arcs)")

    dij = dijkstra_multicritere(G, args.src, args.dst)
    print("\n=== DIJKSTRA", args.src, "->", args.dst, "===")
    for w, r in dij.items():
        print(f"{w:10s} sauts={r['sauts']} coût={r['cout_eur']:8.2f} € délai={r['duree_h']:6.2f} h "
              f"CO2={r['co2_kg']:7.2f} kg modes={'/'.join(sorted(set(r['modes'])))} "
              f"BF_ok={r.get('validation_bellman_ford', '-')}")

    yen = yen_alternatives(G, args.src, args.dst, "score", k=5)
    print("\n=== YEN (k=5, score composite) ===")
    for i, y in enumerate(yen, 1):
        print(f"#{i} coût={y['cout_eur']:8.2f} délai={y['duree_h']:6.2f} CO2={y['co2_kg']:7.2f} via {' > '.join(y['chemin'][1:-1])}")

    cent = centralites(G)
    print("\n=== BETWEENNESS CENTRALITY (top 10) ===")
    for t in cent["top_betweenness"]:
        print(f"{t['site_id']:8s} {t['type']:11s} {t['ville']:18s} bc={t['betweenness']:.4f} rang_degre={t['rang_degre']}")
    print("Spearman(betweenness, degré) =", cent["spearman_betweenness_degre"],
          "| recouvrement top10 =", cent["recouvrement_top10"], "| approx k=100 :", cent["approximation_k100"])

    # On compare la fermeture de 5 sites : les 2 premiers en betweenness, le 1er en degré
    # (parmi les hubs PLT/ENT/PORT, next(...) prend le premier qui convient) et 2 hubs tirés au hasard.
    pairs = od_pairs(G, 300)
    deg_top = next(d["site_id"] for d in cent["top_degre"] if d["site_id"].split("-")[0] in ("PLT", "ENT", "PORT"))
    rng = random.Random(SEED)
    hubs = [n for n, d in G.nodes(data=True) if d.get("type") in ("PLATEFORME", "ENTREPOT")]
    ruptures = []
    for strat, site in [("betweenness #1", cent["top_betweenness"][0]["site_id"]),
                        ("betweenness #2", cent["top_betweenness"][1]["site_id"]),
                        ("degré #1", deg_top), ("hasard", rng.choice(hubs)), ("hasard", rng.choice(hubs))]:
        r = simulate_rupture(G, site, pairs)
        r["strategie"] = strat
        ruptures.append(r)
    print("\n=== SIMULATION FICTIVE DE RUPTURE (300 paires fournisseur -> client) ===")
    for r in ruptures:
        print(f"{r['strategie']:15s} {r['site_ferme']:8s} impactées={r['paires_impactees']:3d} coupées={r['paires_coupees']:3d} "
              f"hausse moy={r['hausse_moyenne_pct']:5.1f} % max={r['hausse_max_pct']:6.1f} %")

    OUTPUT_DIR.mkdir(exist_ok=True)
    figures(G, dij, yen, cent, ruptures, OUTPUT_DIR / "figures", args.src, args.dst)
    out = {"source": source, "graphe": {"noeuds": G.number_of_nodes(), "troncons": G.number_of_edges()},
           "moyennes_normalisation": {k: round(v, 2) for k, v in moy.items()},
           "dijkstra": dij, "yen": yen, "centralite": {k: v for k, v in cent.items() if not k.startswith("_")},
           "ruptures": ruptures}
    (OUTPUT_DIR / "algorithmes_resultats.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nRésultats : outputs/algorithmes_resultats.json ; figures : outputs/figures/")


if __name__ == "__main__":
    main()
