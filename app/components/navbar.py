"""Barre supérieure : fil d'Ariane, état du système, dernière actualisation réelle, bouton Actualiser."""
import streamlit as st

from app.components.badges import badge, esc
from app.components.cards import html
from app.components.icons import icon


def system_badge(ctx) -> str:
    if ctx.mongo_ok and ctx.neo4j_ok:
        return badge("Système opérationnel", "success", dot=True, live=True)
    if ctx.mongo_ok or ctx.neo4j_ok:
        down = "Neo4j" if ctx.mongo_ok else "MongoDB"
        return badge(f"Mode dégradé · {down} hors ligne", "warning", dot=True,
                     title="Certaines fonctionnalités dépendent de la base indisponible")
    return badge("Bases hors ligne · source locale", "warning", dot=True,
                 title="Les algorithmes fonctionnent sur les fichiers JSON ; les explorateurs de bases sont indisponibles")


def render(section: str, label: str, ctx, on_refresh) -> None:
    with st.container(key="gc-navbar"):
        left, mid, right = st.columns([4.6, 3.6, 1.6], vertical_alignment="center")
        with left:
            html(f'<nav class="gc-crumbs" aria-label="Fil d\'Ariane">{icon("home")}<span>GreenChain</span>'
                 f'{icon("chevron")}<span>{esc(section.capitalize())}</span>{icon("chevron")}'
                 f'<span class="gc-crumbs__current" aria-current="page">{esc(label)}</span></nav>')
        with mid:
            when = ctx.loaded_at.strftime("%d/%m/%Y à %H:%M:%S")
            html(f'<div class="gc-navmeta"><span class="gc-navmeta__time" title="Chargement du graphe">'
                 f'{icon("clock")}Données chargées le {esc(when)}</span>{system_badge(ctx)}</div>')
        with right:
            if st.button("Actualiser", icon=":material/refresh:", key="gc-refresh", width="stretch",
                         help="Recharge le graphe, vérifie les connexions et vide les caches de calcul"):
                on_refresh()
                st.session_state["gc_flash"] = "Données et connexions actualisées"
                st.rerun()
    flash = st.session_state.pop("gc_flash", None)
    if flash:
        st.toast(flash, icon=":material/check_circle:")
