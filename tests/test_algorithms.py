"""Tests de validation des algorithmes (pytest). Fonctionnent hors ligne (source JSON)."""
import sys
from pathlib import Path

import networkx as nx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytics import graph_algorithms as ga  # noqa: E402


@pytest.fixture(scope="module")
def G():
    nodes, edges = ga.load_from_json()
    g = ga.build_multigraph(nodes, edges)
    ga.add_composite_weight(g)
    return g


def test_volumes(G):
    assert G.number_of_nodes() >= 350 and G.number_of_edges() >= 1400


def test_dijkstra_optimalite_par_critere(G):
    res = ga.dijkstra_multicritere(G, "FOU-001", "CLI-100")
    # chaque itinéraire est optimal pour son propre critère
    for w in ga.CRITERES:
        assert all(res[w][w] <= res[o][w] + 1e-6 for o in ga.CRITERES)
        assert res[w]["validation_bellman_ford"]


def test_dijkstra_sur_graphe_jouet():
    H = nx.DiGraph()
    H.add_weighted_edges_from([("A", "B", 1), ("B", "C", 1), ("A", "C", 5), ("C", "D", 1)], weight="w")
    assert nx.dijkstra_path(H, "A", "D", weight="w") == ["A", "B", "C", "D"]


def test_betweenness_graphe_jouet():
    # Dans un chemin A-B-C, seul B est intermédiaire
    H = nx.path_graph(["A", "B", "C"])
    bc = nx.betweenness_centrality(H, normalized=False)
    assert bc == {"A": 0.0, "B": 1.0, "C": 0.0}


def test_yen_ordonne(G):
    yen = ga.yen_alternatives(G, "FOU-001", "CLI-100", "duree_h", 4)
    d = [y["duree_h"] for y in yen]
    assert d == sorted(d) and len({tuple(y["chemin"]) for y in yen}) == len(yen)


def test_rupture_hub_critique_plus_impactante_que_hasard(G):
    cent = ga.centralites(G)
    pairs = ga.od_pairs(G, 200)
    top = ga.simulate_rupture(G, cent["top_betweenness"][0]["site_id"], pairs)
    faible = min(cent["_bc"], key=lambda n: cent["_bc"][n] if G.nodes[n]["type"] == "PLATEFORME" else 9)
    low = ga.simulate_rupture(G, faible, pairs)
    assert top["paires_impactees"] + top["paires_coupees"] > low["paires_impactees"] + low["paires_coupees"]
