"""Espaces techniques : MongoDB Explorer et Neo4j Explorer."""
import inspect
import json
import re
from datetime import datetime

import pandas as pd
import streamlit as st

from app.components.badges import badge, esc
from app.components.cards import Kpi, callout, card, empty_state, fmt, html, kpi_grid, page_header
from app.components.icons import icon
from config import OUTPUT_DIR

# Ce fichier contient DEUX pages :
#   render_mongo(ctx) -> « MongoDB Explorer » : exécute les requêtes de mongo/queries.py et montre leur code
#   render_neo4j(ctx) -> « Neo4j Explorer »   : exécute les requêtes Cypher de neo4j_db/queries.py
# Les fonctions qui commencent par « _ » sont des aides d'affichage (tableaux, barres, HTML).

# Expression régulière qui découpe la docstring d'une requête, ex. "Q1 (find) — Historique des commandes..."
# en 3 morceaux : id = "Q1", kind = "find", desc = "Historique des commandes...".
_DOC = re.compile(r"^(?P<id>[A-Z]\d+)\s*\((?P<kind>[^)]*)\)\s*[—-]\s*(?P<desc>.+)$", re.S)


def _jsonable(rows):
    return json.loads(json.dumps(rows, default=str))


def _results_table(rows) -> None:
    if not rows:
        empty_state("Aucun résultat", "La requête s'est exécutée correctement mais n'a renvoyé aucun document.",
                    icon_name="search")
        return
    df = pd.json_normalize(_jsonable(rows), sep=".")
    for c in df.columns:  # listes -> texte lisible
        if df[c].map(lambda v: isinstance(v, list)).any():
            df[c] = df[c].map(lambda v: ", ".join(map(str, v)) if isinstance(v, list) else v)
    st.dataframe(df, hide_index=True, width="stretch")


def _archived(name: str):
    """Dernière mesure enregistrée par les scripts du projet (outputs/), affichée comme telle."""
    p = OUTPUT_DIR / name
    if not p.exists():
        return None, None
    return json.loads(p.read_text(encoding="utf-8")), datetime.fromtimestamp(p.stat().st_mtime)


def _bars(rows, tone_before="danger", tone_after="success") -> str:
    """rows : (libellé, avant, après). Barres proportionnelles au maximum de la ligne."""
    out = []
    for label, before, after in rows:
        top = max(before, after, 1)
        out.append(
            f'<div><div class="gc-bar__top"><span>{esc(label)}</span><b>{fmt(before)} → {fmt(after)}</b></div>'
            f'<div class="gc-tone-{tone_before}"><div class="gc-bar__track"><div class="gc-bar__fill" '
            f'style="width:{before / top * 100:.2f}%"></div></div></div>'
            f'<div class="gc-tone-{tone_after}" style="margin-top:4px"><div class="gc-bar__track"><div class="gc-bar__fill" '
            f'style="width:{max(after / top * 100, 0.6):.2f}%"></div></div></div></div>')
    return '<div class="gc-bars">' + "".join(out) + "</div>"


def _ops(ops, hot=("COLLSCAN", "NodeByLabelScan", "AllNodesScan", "SORT"), good=("IXSCAN", "NodeIndexSeek")) -> str:
    chips = []
    for o in ops:
        cls = "gc-op--hot" if o in hot else "gc-op--good" if o in good else ""
        chips.append(f'<span class="gc-op {cls}">{esc(o)}</span>')
    return '<div class="gc-ops">' + '<span class="gc-op-sep">←</span>'.join(chips) + "</div>"


def _side(title, tone, tag, body) -> str:
    return (f'<div class="gc-compare__side gc-tone-{tone}"><div class="gc-compare__label">'
            f'<span class="gc-compare__title">{esc(title)}</span>{badge(tag, tone, dot=True)}</div>'
            f'<div class="gc-compare__rows">{body}</div></div>')


def _row(label, value, unit="") -> str:
    return f'<div class="gc-compare__row"><span>{esc(label)}</span><b>{esc(value)} <small>{esc(unit)}</small></b></div>'


def _ratio(before, after) -> str:
    if after and before:
        return f"÷ {fmt(before / after, 0 if before / after >= 10 else 1)}"
    return "—"


# ===========================================================================
# MongoDB
# ===========================================================================
def render_mongo(ctx) -> None:
    from mongo import queries as mq

    page_header("Espace technique", "MongoDB Explorer",
                "Les 10 requêtes documentées du projet (dont 5 pipelines d'agrégation) et la mesure explain() de l'index composé.",
                aside=badge(f"{len(mq.QUERIES)} requêtes", "neutral", square=True)
                + (badge("Connecté", "success", dot=True, live=True) if ctx.mongo_ok else badge("Hors ligne", "danger", dot=True)))

    def label(f):
        m = _DOC.match(f.__doc__.strip())
        return f"{m['id']} · {m['desc']}" if m else f.__doc__.strip()

    with card("mongo-query", "Requête", "Sélectionnez une requête pour afficher son objectif, son code et ses résultats",
              icon_name="database"):
        fn = st.selectbox("Requête", mq.QUERIES, format_func=label, key="gc_mongo_q", label_visibility="collapsed")
        m = _DOC.match(fn.__doc__.strip())
        kind = m["kind"] if m else ""
        agg = "agrégation" in kind
        html('<div class="gc-badges" style="margin:4px 0 2px">'
             + badge(m["id"] if m else fn.__name__, "green", square=True, mono=True)
             + badge("Pipeline d'agrégation" if agg else "Requête find", "violet" if agg else "info", square=True)
             + badge(kind, "neutral", square=True, mono=True) + badge(fn.__name__ + "()", "muted", square=True, mono=True)
             + "</div>")

    res_col, code_col = st.columns([1, 1], gap="medium")
    with code_col:
        with card("mongo-code", "Code de la requête", f"mongo/queries.py · {fn.__name__}", icon_name="code", tone="neutral"):
            st.code(inspect.getsource(fn), language="python", line_numbers=True, wrap_lines=True)
    with res_col:
        with card("mongo-res", "Résultats", None if ctx.db is not None else "Exécution impossible : MongoDB hors ligne",
                  icon_name="search", tone="info"):
            if ctx.db is None:
                _mongo_offline()
            else:
                with st.spinner("Exécution de la requête…"):
                    res = fn(ctx.db)
                html('<div class="gc-badges" style="margin-bottom:8px">'
                     + badge(f"{len(res)} résultat(s)", "success", icon_name="check")
                     + (badge("20 premiers affichés", "neutral") if len(res) > 20 else "") + "</div>")
                t_table, t_json = st.tabs(["Tableau", "JSON (20 premiers)"])
                with t_table:
                    _results_table(res[:20])
                with t_json:
                    st.json(_jsonable(res[:20]), expanded=2)

    # ---- explain() avant / après index ----
    with card("mongo-explain", "Performance : explain() avant / après index",
              "Q1 · commandes.find({client_id, statut}).sort({date_commande: -1}) · index composé ix_client_statut_date",
              icon_name="gauge", tone="warning"):
        data, when = st.session_state.get("gc_res_mongo_explain"), None
        if ctx.db is not None:
            with st.container(key="gc-danger-explain"):
                if st.button("Mesurer explain() avant / après index (Q1)", icon=":material/speed:",
                             help="Supprime puis recrée l'index ix_client_statut_date pour mesurer les deux plans"):
                    with st.spinner("Mesure en cours (suppression puis recréation de l'index)…"):
                        data = _jsonable(mq.explain_before_after(ctx.db))
                    st.session_state["gc_res_mongo_explain"] = data
                    st.toast("Mesure explain() terminée", icon=":material/check_circle:")
        if data is None:
            data, when = _archived("mongo_explain.json")
            if data is None:
                empty_state("Aucune mesure", "Lancez la mesure pour comparer les plans d'exécution.", icon_name="gauge")
                return
            callout(f"Dernière mesure enregistrée dans <b>outputs/mongo_explain.json</b> le {esc(when.strftime('%d/%m/%Y à %H:%M'))}"
                    + (" — lancez une nouvelle mesure ci-dessus." if ctx.db is not None else
                       " — MongoDB hors ligne, nouvelle mesure impossible."), tone="neutral", icon_name="clock")
        _explain_view(data)


def _explain_view(data) -> None:
    av, ap = data["avant_index"], data["apres_index"]
    kpi_grid([
        Kpi("Documents examinés", f"{fmt(av['docsExamined'])} → {fmt(ap['docsExamined'])}", icon_name="search",
            tone="success", meta=f"Réduction {_ratio(av['docsExamined'], ap['docsExamined'])}"),
        Kpi("Clés d'index examinées", f"{fmt(av['keysExamined'])} → {fmt(ap['keysExamined'])}", icon_name="layers",
            tone="info", meta="Parcours de l'index après création"),
        Kpi("Documents renvoyés", f"{fmt(av['nReturned'])} → {fmt(ap['nReturned'])}", icon_name="check-circle",
            tone="neutral", meta="Résultat identique attendu"),
        Kpi("Temps d'exécution", f"{fmt(av['ms'])} → {fmt(ap['ms'])}", "ms", icon_name="timer", tone="warning",
            meta="executionTimeMillis"),
    ], min_width=170)
    html('<div style="height:12px"></div><div class="gc-compare">'
         + _side("Sans index", "danger", av["plan"].split(" <- ")[-1],
                 f'<div class="gc-compare__row"><span>Plan</span></div>{_ops(av["plan"].split(" <- "))}'
                 + _row("Documents examinés", fmt(av["docsExamined"])) + _row("Clés examinées", fmt(av["keysExamined"])))
         + f'<div class="gc-compare__arrow">{icon("arrow-right")}</div>'
         + _side("Avec index composé", "success", ap["plan"].split(" <- ")[-1],
                 f'<div class="gc-compare__row"><span>Plan</span></div>{_ops(ap["plan"].split(" <- "))}'
                 + _row("Documents examinés", fmt(ap["docsExamined"])) + _row("Clés examinées", fmt(ap["keysExamined"])))
         + "</div>")
    html('<div style="height:14px"></div>' + _bars([("Documents examinés (avant → après)", av["docsExamined"], ap["docsExamined"])]))
    with st.expander("Résultat brut explain()"):
        st.json(data)


def _mongo_offline() -> None:
    empty_state("MongoDB hors ligne", "Le code de la requête reste consultable. Démarrez la base avec "
                "<code>docker compose up</code> puis cliquez sur <b>Actualiser</b> pour exécuter les requêtes.",
                icon_name="database", tone="danger")


# ===========================================================================
# Neo4j
# ===========================================================================
def render_neo4j(ctx) -> None:
    from neo4j_db import queries as cq

    page_header("Espace technique", "Neo4j Explorer",
                "Requêtes Cypher du projet (parcours, motifs, agrégations) et mesure PROFILE avant / après index.",
                aside=badge(f"{len(cq.QUERIES)} requêtes", "neutral", square=True)
                + (badge("Connecté", "success", dot=True, live=True) if ctx.neo4j_ok else badge("Hors ligne", "danger", dot=True)))

    with card("neo-query", "Requête Cypher", "Sélectionnez une requête pour afficher son objectif, son code et ses résultats",
              icon_name="graph", tone="violet"):
        q = st.selectbox("Requête", cq.QUERIES, format_func=lambda x: f"{x[0]} — {x[1]}", key="gc_neo_q",
                         label_visibility="collapsed")
        params = q[3] if len(q) > 3 else {}
        chips = "".join(badge(f"${k} = {json.dumps(v, ensure_ascii=False)}", "violet", square=True, mono=True)
                        for k, v in params.items())
        html('<div class="gc-badges" style="margin:4px 0 2px">' + badge(q[0], "green", square=True, mono=True)
             + (chips or badge("Sans paramètre", "muted", square=True)) + "</div>")

    res_col, code_col = st.columns([1, 1], gap="medium")
    with code_col:
        with card("neo-code", "Code Cypher", "neo4j_db/queries.py", icon_name="code", tone="neutral"):
            st.code(inspect.cleandoc(q[2]), language="cypher", line_numbers=True, wrap_lines=True)
    with res_col:
        with card("neo-res", "Résultats", None if ctx.drv else "Exécution impossible : Neo4j hors ligne",
                  icon_name="search", tone="info"):
            if not ctx.drv:
                empty_state("Neo4j hors ligne", "Le code Cypher reste consultable. Démarrez la base avec "
                            "<code>docker compose up</code> puis cliquez sur <b>Actualiser</b>.", icon_name="graph",
                            tone="danger")
            else:
                with st.spinner("Exécution de la requête Cypher…"):
                    with ctx.drv.session() as s:
                        rows = s.run(q[2], **(q[3] if len(q) > 3 else {})).data()
                html('<div class="gc-badges" style="margin-bottom:8px">'
                     + badge(f"{len(rows)} ligne(s)", "success", icon_name="check") + "</div>")
                if rows:
                    df = pd.DataFrame(rows)
                    for c in df.columns:
                        if df[c].map(lambda v: isinstance(v, list)).any():
                            df[c] = df[c].map(lambda v: " → ".join(map(str, v)) if isinstance(v, list) else v)
                    st.dataframe(df, width="stretch", hide_index=True)
                else:
                    empty_state("Aucun résultat", "La requête n'a renvoyé aucune ligne.", icon_name="search")

    with card("neo-profile", "Performance : PROFILE avant / après index",
              "Recherche de clients par ville · index :Client(ville)", icon_name="gauge", tone="warning"):
        data, when = st.session_state.get("gc_res_neo_profile"), None
        if ctx.drv:
            with st.container(key="gc-danger-profile"):
                if st.button("Mesurer PROFILE avant / après index", icon=":material/speed:",
                             help="Supprime puis recrée l'index client_ville pour comparer les plans"):
                    with st.spinner("Mesure PROFILE en cours…"):
                        with ctx.drv.session() as s:
                            data = _jsonable(cq.profile_before_after(s))
                    st.session_state["gc_res_neo_profile"] = data
                    st.toast("Mesure PROFILE terminée", icon=":material/check_circle:")
        if data is None:
            data, when = _archived("neo4j_profile.json")
            if data is None:
                empty_state("Aucune mesure", "Lancez la mesure pour comparer les plans d'exécution.", icon_name="gauge")
                return
            callout(f"Dernière mesure enregistrée dans <b>outputs/neo4j_profile.json</b> le {esc(when.strftime('%d/%m/%Y à %H:%M'))}"
                    + (" — lancez une nouvelle mesure ci-dessus." if ctx.drv else
                       " — Neo4j hors ligne, nouvelle mesure impossible."), tone="neutral", icon_name="clock")
        _profile_view(data)


def _profile_view(data) -> None:
    av, ap = data["avant_index"], data["apres_index"]
    st.code(data["requete"], language="cypher")
    kpi_grid([
        Kpi("DB hits", f"{fmt(av['db_hits'])} → {fmt(ap['db_hits'])}", icon_name="zap", tone="success", accent=True,
            meta=f"Réduction {_ratio(av['db_hits'], ap['db_hits'])}"),
        Kpi("Opérateurs du plan", f"{len(av['operateurs'])} → {len(ap['operateurs'])}", icon_name="layers", tone="info",
            meta="Nombre d'opérateurs PROFILE"),
    ], min_width=220)
    html('<div style="height:12px"></div><div class="gc-compare">'
         + _side("Sans index", "danger", av["operateurs"][-1], _ops(av["operateurs"]) + _row("DB hits", fmt(av["db_hits"])))
         + f'<div class="gc-compare__arrow">{icon("arrow-right")}</div>'
         + _side("Avec index :Client(ville)", "success", ap["operateurs"][-1], _ops(ap["operateurs"]) + _row("DB hits", fmt(ap["db_hits"])))
         + "</div>")
    html('<div style="height:14px"></div>' + _bars([("DB hits (avant → après)", av["db_hits"], ap["db_hits"])]))
    with st.expander("Résultat brut PROFILE"):
        st.json(data)
