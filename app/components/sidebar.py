"""Sidebar GreenChain : marque, navigation par catégories, état réel des connexions."""
import streamlit as st

from app.components.badges import esc, status_badge
from app.components.cards import html
from app.components.icons import LOGO_MARK, icon

SOURCE_LABELS = {"neo4j": "Neo4j", "mongo": "MongoDB", "json": "fichiers JSON locaux"}


def render(sections: dict, current_key: str, ctx) -> None:
    """sections : {libellé de catégorie: [PageDef, ...]} ; chaque PageDef porte .key, .label, .icon, .page."""
    with st.sidebar:
        html(f'<div class="gc-brand">{LOGO_MARK}<div><div class="gc-brand__name">GreenChain</div>'
             '<div class="gc-brand__tag">Supply Chain Intelligence</div></div></div>')

        for section, pages in sections.items():
            html(f'<div class="gc-nav-section">{esc(section)}</div>')
            for p in pages:
                prefix = "gcnavon" if p.key == current_key else "gcnav"
                with st.container(key=f"{prefix}-{p.key}"):
                    st.page_link(p.page, label=p.label, icon=p.icon, width="stretch")

        _connections(ctx)


def _connections(ctx) -> None:
    rows = [
        ("database", "MongoDB", ctx.mongo_host, ctx.mongo_ok),
        ("graph", "Neo4j", ctx.neo4j_host, ctx.neo4j_ok),
    ]
    body = "".join(
        f'<div class="gc-conn__row"><span class="gc-conn__icon">{icon(ic)}</span><div class="gc-conn__text">'
        f'<div class="gc-conn__name">{esc(name)}</div><div class="gc-conn__detail">{esc(host)}</div></div>'
        f'<span class="gc-conn__state">{status_badge(ok)}</span></div>'
        for ic, name, host, ok in rows)
    src = SOURCE_LABELS.get(ctx.source, ctx.source)
    html(f'<div class="gc-conn"><div class="gc-conn__title">État des connexions</div>{body}'
         f'<div class="gc-conn__foot">Graphe chargé depuis <b>{esc(src)}</b><br>'
         f'Données synthétiques (aucune donnée réelle d\'entreprise)</div></div>')
