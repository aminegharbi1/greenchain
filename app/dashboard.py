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
from app.views import critical, explorers, overview, routes, rupture  # noqa: E402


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
]

apply_theme()
CTX = core.context()


def _runner(p: PageDef):
    def run():
        p.render(CTX)
    run.__name__ = p.key.replace("-", "_")
    return run


for p in PAGES:
    p.page = st.Page(_runner(p), title=p.label, icon=p.icon, url_path=p.key, default=p.default)

current_page = st.navigation([p.page for p in PAGES], position="hidden")
current = next(p for p in PAGES if p.label == current_page.title)

sections: dict = {}
for p in PAGES:
    sections.setdefault(p.section, []).append(p)

sidebar.render(sections, current.key, CTX)
navbar.render(current.section, current.label, CTX, core.refresh_all)
current_page.run()
