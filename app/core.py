"""Accès aux données pour l'interface : graphe, connexions MongoDB / Neo4j et caches Streamlit.

Le chargement et les connexions sont identiques à la version précédente du tableau de bord ;
seuls l'horodatage du chargement et la vérification périodique de l'état des connexions ont été ajoutés
pour la navbar et la sidebar (aucune logique métier ici).
"""
from dataclasses import dataclass
from datetime import datetime

import networkx as nx
import streamlit as st

from analytics import graph_algorithms as ga
from config import MONGO_DB, MONGO_URI, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER


@st.cache_resource
def graph():
    nodes, edges, src = ga.load("auto")
    G = ga.build_multigraph(nodes, edges)
    ga.add_composite_weight(G)
    return G, src, datetime.now()


@st.cache_resource
def mongo_db():
    try:
        from pymongo import MongoClient
        c = MongoClient(MONGO_URI, serverSelectionTimeoutMS=2000)
        c.admin.command("ping")
        return c[MONGO_DB]
    except Exception:  # noqa: BLE001
        return None


@st.cache_resource
def neo4j_driver():
    try:
        from neo4j import GraphDatabase
        d = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        d.verify_connectivity()
        return d
    except Exception:  # noqa: BLE001
        return None


@st.cache_data
def centralites_cached():
    G, _, _ = graph()
    c = ga.centralites(G)
    return {k: v for k, v in c.items()}


# ---------------------------------------------------------------------------
# État réel des connexions (re-vérifié au plus toutes les 30 s, jamais simulé)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=30, show_spinner=False)
def _mongo_alive(_db, uri: str) -> bool:
    try:
        _db.client.admin.command("ping")
        return True
    except Exception:  # noqa: BLE001
        return False


@st.cache_data(ttl=30, show_spinner=False)
def _neo4j_alive(_drv, uri: str) -> bool:
    try:
        _drv.verify_connectivity()
        return True
    except Exception:  # noqa: BLE001
        return False


def _host(uri: str) -> str:
    return uri.split("://", 1)[-1].split("@")[-1].split("/")[0]


@dataclass
class Context:
    G: nx.MultiDiGraph
    source: str
    loaded_at: datetime
    db: object
    drv: object
    mongo_ok: bool
    neo4j_ok: bool
    mongo_host: str
    neo4j_host: str
    fours: list
    clients: list
    hubs: list


def context() -> Context:
    G, source, loaded_at = graph()
    db, drv = mongo_db(), neo4j_driver()
    mongo_ok = db is not None and _mongo_alive(db, MONGO_URI)
    neo4j_ok = drv is not None and _neo4j_alive(drv, NEO4J_URI)
    types = nx.get_node_attributes(G, "type")
    return Context(
        G=G, source=source, loaded_at=loaded_at,
        db=db if mongo_ok else None, drv=drv if neo4j_ok else None,
        mongo_ok=mongo_ok, neo4j_ok=neo4j_ok, mongo_host=_host(MONGO_URI), neo4j_host=_host(NEO4J_URI),
        fours=sorted(n for n, t in types.items() if t == "FOURNISSEUR"),
        clients=sorted(n for n, t in types.items() if t == "CLIENT"),
        hubs=sorted(n for n, t in types.items() if t in ("PLATEFORME", "ENTREPOT", "PORT")),
    )


def refresh_all() -> None:
    """Bouton « Actualiser » : recharge le graphe, rétablit les connexions et vide les caches de calcul."""
    st.cache_resource.clear()
    st.cache_data.clear()
    for k in [k for k in st.session_state if str(k).startswith("gc_res_")]:
        del st.session_state[k]


def site_label(G, site_id: str) -> str:
    """Libellé lisible d'un site pour les listes déroulantes : « FOU-001 · Lyon »."""
    d = G.nodes[site_id]
    ville = d.get("ville")
    return f"{site_id} · {ville}" if ville else site_id
