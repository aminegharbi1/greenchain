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

CRITERES = {"cout_eur": "Coût (€)", "duree_h": "Délai (h)", "co2_kg": "CO2 (kg)"}


# ---------------------------------------------------------------------------
# Chargement
# ---------------------------------------------------------------------------
def load_from_neo4j():
    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    with drv.session() as s:
        nodes = s.run("MATCH (n:Site) RETURN n.site_id AS id, n.type AS type, n.nom AS nom, n.ville AS ville, "
                      "n.lat AS lat, n.lon AS lon").data()
        edges = s.run("MATCH (a:Site)-[r:ROUTE_VERS]->(b:Site) RETURN a.site_id AS origine, b.site_id AS destination, "
                      "r.route_id AS route_id, r.mode AS mode, r.distance_km AS distance_km, r.duree_h AS duree_h, "
                      "r.cout_eur AS cout_eur, r.co2_kg AS co2_kg").data()
    drv.close()
    return nodes, edges


def _nodes_from_docs(sites, fours, clients):
    nodes = [{"id": s["site_id"], "type": s["type"], "nom": s["nom"], "ville": s["ville"],
              "lat": s["coord"]["lat"], "lon": s["coord"]["lon"]} for s in sites]
    nodes += [{"id": f["fournisseur_id"], "type": "FOURNISSEUR", "nom": f["raison_sociale"], "ville": f["ville"],
               "lat": f["coord"]["lat"], "lon": f["coord"]["lon"]} for f in fours]
    nodes += [{"id": c["client_id"], "type": "CLIENT", "nom": c["nom"], "ville": c["ville"],
               "lat": c["coord"]["lat"], "lon": c["coord"]["lon"]} for c in clients]
    return nodes


def load_from_mongo():
    from pymongo import MongoClient
    db = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)[MONGO_DB]
    nodes = _nodes_from_docs(list(db.sites.find()), list(db.fournisseurs.find()), list(db.clients.find()))
    return nodes, list(db.routes.find({"actif": True}, {"_id": 0}))


def load_from_json():
    def rd(n):
        return json.loads((DATA_DIR / f"{n}.json").read_text(encoding="utf-8"))
    return _nodes_from_docs(rd("sites"), rd("fournisseurs"), rd("clients")), [r for r in rd("routes") if r["actif"]]


def load(source="auto"):
    order = {"auto": ["neo4j", "mongo", "json"], "neo4j": ["neo4j"], "mongo": ["mongo"], "json": ["json"]}[source]
    for src in order:
        try:
            nodes, edges = {"neo4j": load_from_neo4j, "mongo": load_from_mongo, "json": load_from_json}[src]()
            return nodes, edges, src
        except Exception as e:  # noqa: BLE001
            print(f"[info] source {src} indisponible : {type(e).__name__}")
    raise RuntimeError("Aucune source de données disponible")


def build_multigraph(nodes, edges):
    G = nx.MultiDiGraph()
    for n in nodes:
        G.add_node(n["id"], **n)
    for e in edges:
        G.add_edge(e["origine"], e["destination"], key=e.get("route_id"), **e)
    return G


def add_composite_weight(G, w_cout=1 / 3, w_duree=1 / 3, w_co2=1 / 3):
    """Score composite : somme pondérée des critères normalisés par leur moyenne (sans unité)."""
    moy = {c: statistics.mean(d[c] for *_, d in G.edges(data=True)) for c in CRITERES}
    for *_, d in G.edges(data=True):
        d["score"] = w_cout * d["cout_eur"] / moy["cout_eur"] + w_duree * d["duree_h"] / moy["duree_h"] \
            + w_co2 * d["co2_kg"] / moy["co2_kg"]
    return moy


def collapse(G, weight):
    """Graphe simple orienté : pour chaque couple (a, b), on garde le tronçon (mode) qui minimise `weight`."""
    H = nx.DiGraph()
    H.add_nodes_from(G.nodes(data=True))
    for a, b, d in G.edges(data=True):
        if not H.has_edge(a, b) or d[weight] < H[a][b][weight]:
            H.add_edge(a, b, **d)
    return H


# ---------------------------------------------------------------------------
# 1. Dijkstra
# ---------------------------------------------------------------------------
def path_summary(H, path):
    legs = [H[a][b] for a, b in zip(path, path[1:])]
    return {"chemin": path, "sauts": len(legs), "modes": [l["mode"] for l in legs],
            "cout_eur": round(sum(l["cout_eur"] for l in legs), 2),
            "duree_h": round(sum(l["duree_h"] for l in legs), 2),
            "co2_kg": round(sum(l["co2_kg"] for l in legs), 2),
            "distance_km": round(sum(l["distance_km"] for l in legs), 1)}


def dijkstra_multicritere(G, src, dst):
    res = {}
    for w in list(CRITERES) + ["score"]:
        H = collapse(G, w)
        t0 = time.perf_counter()
        length, path = nx.single_source_dijkstra(H, src, dst, weight=w)
        ms = (time.perf_counter() - t0) * 1000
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
    H = collapse(G, weight)
    return [path_summary(H, p) for p in islice(nx.shortest_simple_paths(H, src, dst, weight=weight), k)]


# ---------------------------------------------------------------------------
# 3. Betweenness centrality
# ---------------------------------------------------------------------------
def centralites(G, top=10):
    H = collapse(G, "duree_h")
    t0 = time.perf_counter()
    bc = nx.betweenness_centrality(H, weight="duree_h", normalized=True)
    t_exact = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    bc_approx = nx.betweenness_centrality(H, k=100, weight="duree_h", normalized=True, seed=SEED)
    t_approx = (time.perf_counter() - t0) * 1000
    deg = nx.degree_centrality(H)
    rank = sorted(bc, key=bc.get, reverse=True)
    top_bc = [{"site_id": n, "type": H.nodes[n].get("type"), "ville": H.nodes[n].get("ville"),
               "betweenness": round(bc[n], 4), "degre": round(deg[n], 4),
               "rang_degre": sorted(deg, key=deg.get, reverse=True).index(n) + 1} for n in rank[:top]]
    top_deg = sorted(deg, key=deg.get, reverse=True)[:top]

    def spearman(x, y):
        keys = list(x)
        rx = {k: i for i, k in enumerate(sorted(keys, key=x.get))}
        ry = {k: i for i, k in enumerate(sorted(keys, key=y.get))}
        n = len(keys)
        return 1 - 6 * sum((rx[k] - ry[k]) ** 2 for k in keys) / (n * (n * n - 1))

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
    rng = random.Random(SEED)
    fours = [x for x, d in G.nodes(data=True) if d.get("type") == "FOURNISSEUR"]
    clients = [x for x, d in G.nodes(data=True) if d.get("type") == "CLIENT"]
    return [(rng.choice(fours), rng.choice(clients)) for _ in range(n)]


def simulate_rupture(G, site, pairs, weight="duree_h"):
    H = collapse(G, weight)
    H2 = H.copy()
    H2.remove_node(site)
    hausse, coupes, impactes = [], 0, 0
    for s, t in pairs:
        try:
            base = nx.dijkstra_path_length(H, s, t, weight=weight)
        except nx.NetworkXNoPath:
            continue
        try:
            after = nx.dijkstra_path_length(H2, s, t, weight=weight)
            if after > base + 1e-9:
                impactes += 1
                hausse.append((after - base) / base * 100)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            coupes += 1
    return {"site_ferme": site, "type": G.nodes[site].get("type"), "paires_testees": len(pairs),
            "paires_impactees": impactes, "paires_coupees": coupes,
            "hausse_moyenne_pct": round(statistics.mean(hausse), 1) if hausse else 0.0,
            "hausse_max_pct": round(max(hausse), 1) if hausse else 0.0}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def figures(G, dij, yen, cent, ruptures, fig_dir, src, dst):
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
