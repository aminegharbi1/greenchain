"""
Tableau de bord Streamlit de GreenChain.
Lancement : streamlit run app/dashboard.py
"""
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

st.set_page_config(page_title="GreenChain | Supply Chain Intelligence", page_icon=":material/eco:", layout="wide",
                   initial_sidebar_state="expanded")

from app import core  # noqa: E402
from app.components import navbar, sidebar  # noqa: E402
from app.components.theme import apply_theme  # noqa: E402
from app.views import commandes, critical, explorers, overview, produits, routes, rupture, stocks  # noqa: E402


# Fonctionnement : Streamlit exécute CE fichier de haut en bas à chaque clic de l'utilisateur.
#   1. On décrit les 6 pages (liste PAGES).
#   2. On prépare ctx avec core.context() : graphe + connexions aux bases.
#   3. On affiche la sidebar et la barre du haut.
#   4. On exécute la fonction render(ctx) de la page choisie (dernière ligne : current_page.run()).

# PageDef décrit une page : identifiant d'URL, titre, rubrique du menu, icône, et la fonction qui l'affiche.
@dataclass
class PageDef:
    key: str
    label: str
    section: str
    icon: str
    render: Callable
    default: bool = False
    page: object = None


PAGES = [
    PageDef("dashboard", "Tableau de bord", "Principal", ":material/space_dashboard:", overview.render, default=True),
    PageDef("itineraires", "Optimisation des itinéraires", "Intelligence logistique", ":material/route:", routes.render),
    PageDef("sites-critiques", "Sites critiques", "Intelligence logistique", ":material/hub:", critical.render),
    PageDef("simulation-rupture", "Simulation de rupture", "Intelligence logistique", ":material/crisis_alert:",
            rupture.render),
    PageDef("mongodb", "MongoDB Explorer", "Espace technique", ":material/database:", explorers.render_mongo),
    PageDef("neo4j", "Neo4j Explorer", "Espace technique", ":material/account_tree:", explorers.render_neo4j),
    PageDef("produits", "Gestion des produits", "Gestion des données", ":material/inventory_2:", produits.render),
    PageDef("commandes", "Gestion des commandes", "Gestion des données", ":material/receipt_long:", commandes.render),
    PageDef("stocks", "Gestion des stocks", "Gestion des données", ":material/warehouse:", stocks.render),
]

apply_theme()
CTX = core.context()


def _runner(p: PageDef):
    # st.Page attend une fonction SANS paramètre. On fabrique donc une petite fonction run()
    # qui appelle p.render(CTX) : c'est elle qui transmet ctx à la page.
    def run():
        p.render(CTX)
    run.__name__ = p.key.replace("-", "_")
    return run


for p in PAGES:
    p.page = st.Page(_runner(p), title=p.label, icon=p.icon, url_path=p.key, default=p.default)

# st.navigation renvoie la page demandée par l'utilisateur (menu Streamlit masqué : on dessine le nôtre).
current_page = st.navigation([p.page for p in PAGES], position="hidden")
# On retrouve la PageDef correspondante (next(...) = le premier élément qui vérifie la condition).
current = next(p for p in PAGES if p.label == current_page.title)

# Regroupe les pages par rubrique pour la sidebar : {"Principal": [...], "Intelligence logistique": [...], ...}
sections: dict = {}
for p in PAGES:
    sections.setdefault(p.section, []).append(p)

sidebar.render(sections, current.key, CTX)
navbar.render(current.section, current.label, CTX, core.refresh_all)
current_page.run()
