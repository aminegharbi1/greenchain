"""Simulation (fictive) de rupture d'un site : analyse de résilience du réseau."""
import networkx as nx
import streamlit as st

from analytics import graph_algorithms as ga
from app.components import charts
from app.components.badges import badge, esc, type_badge
from app.components.cards import Kpi, card, empty_state, fmt, html, kpi_grid, page_header, panel
from app.components.icons import icon
from app.components.theme import FAINT, WARNING
from app.core import centralites_cached, site_label
from app.views.routes import path_html

RES_KEY = "gc_res_rupture"


def render(ctx) -> None:
    G = ctx.G
    page_header("Intelligence logistique", "Simulation de rupture",
                "Simulation fictive de la fermeture d'un site : impact sur les itinéraires optimaux (critère délai).",
                aside=badge("Scénario fictif", "warning", square=True))

    cent = centralites_cached()
    stored = st.session_state.get(RES_KEY)
    default_site = cent["top_betweenness"][0]["site_id"]
    d_site, d_n = stored["params"] if stored else (default_site, 300)

    cfg, summary = st.columns([1, 2.25], gap="medium")
    with cfg:
        with panel("rupture", "Scénario", "Site fermé et échantillon testé", icon_name="power"):
            with st.form("gc-rupture-form", border=False):
                site = st.selectbox("Site à fermer", ctx.hubs, index=ctx.hubs.index(d_site) if d_site in ctx.hubs else 0,
                                    format_func=lambda n: f"{site_label(G, n)} · {G.nodes[n].get('type', '').capitalize()}")
                n = st.slider("Nombre de paires fournisseur → client testées", 50, 500, d_n, 50)
                submitted = st.form_submit_button("Lancer la simulation", type="primary", icon=":material/play_arrow:",
                                                  width="stretch")
            rank = next((i for i, r in enumerate(cent["top_betweenness"], 1) if r["site_id"] == d_site), None)
            hint = (f"{esc(d_site)} est n°{rank} du classement de betweenness." if rank
                    else f"{esc(d_site)} ne figure pas dans le top 10 de betweenness.")
            html(f'<div class="gc-weights-legend" style="margin-top:10px;line-height:1.5">{hint}</div>')

    # Même logique que la page itinéraires : on ne relance la simulation qu'à la première visite
    # ou après un clic avec des paramètres différents.
    params = (site, int(n))
    if stored is None or (submitted and params != stored["params"]):
        with summary:
            with st.spinner(f"Simulation de la fermeture de {site} sur {n} paires…"):
                # n paires fournisseur -> client tirées au hasard, puis simulation de la fermeture du site.
                # r = {"paires_impactees": ..., "paires_coupees": ..., "hausse_moyenne_pct": ..., ...}
                r = ga.simulate_rupture(G, site, ga.od_pairs(G, n))
        stored = {"params": params, "r": r}
        st.session_state[RES_KEY] = stored
        if submitted:
            st.toast("Simulation terminée", icon=":material/check_circle:")
            st.rerun()

    r = stored["r"]
    site = stored["params"][0]
    tested = max(r["paires_testees"], 1)

    with summary:
        with card("rupture-sum", f"Impact de la fermeture de {site}",
                  f"{G.nodes[site].get('ville', '')} · {r['paires_testees']} paires fournisseur → client testées",
                  icon_name="alert", tone="warning", aside=type_badge(r["type"])):
            kpi_grid([
                Kpi("Itinéraires dégradés", fmt(r["paires_impactees"]), icon_name="trending-up", tone="warning",
                    meta=f"{r['paires_impactees'] / tested:.1%} des paires testées", accent=True),
                Kpi("Itinéraires coupés", fmt(r["paires_coupees"]), icon_name="link-off", tone="danger",
                    meta=f"{r['paires_coupees'] / tested:.1%} des paires testées", accent=True),
                Kpi("Hausse moyenne du délai", f"{fmt(r['hausse_moyenne_pct'], 1)}", "%", icon_name="timer", tone="warning",
                    meta="Sur les itinéraires dégradés"),
                Kpi("Hausse maximale", f"{fmt(r['hausse_max_pct'], 1)}", "%", icon_name="gauge", tone="danger",
                    meta="Pire itinéraire dégradé"),
            ], min_width=160)
            html('<div style="height:14px"></div><div class="gc-bars">'
                 + _bar("Itinéraires dégradés (contournement plus long)", r["paires_impactees"], tested, "warning")
                 + _bar("Itinéraires coupés (plus aucun chemin)", r["paires_coupees"], tested, "danger")
                 + "</div>")

    # ---- Itinéraire d'exemple : avant / après ----
    with card("rupture-example", "Itinéraire d'exemple : avant / après fermeture",
              "Plus court chemin en délai, sans puis avec le site fermé", icon_name="route", tone="info"):
        s_col, d_col = st.columns(2)
        src = s_col.selectbox("Itinéraire d'exemple : origine", ctx.fours, format_func=lambda x: site_label(G, x),
                              key="gc_rupture_src")
        default_dst = ctx.clients.index("CLI-100") if "CLI-100" in ctx.clients else 0
        dst = d_col.selectbox("Destination", ctx.clients, index=default_dst, format_func=lambda x: site_label(G, x),
                              key="gc_rupture_dst")
        # Exemple concret sur UN trajet : plus court chemin en délai avant (H), puis après fermeture (H2).
        H = ga.collapse(G, "duree_h")
        try:
            before = nx.dijkstra_path(H, src, dst, weight="duree_h")
        except nx.NetworkXNoPath:
            empty_state("Aucun itinéraire initial", "Ces deux sites ne sont pas reliés, même avant fermeture.",
                        icon_name="link-off", tone="muted")
            return
        b = ga.path_summary(H, before)
        try:
            H2 = H.copy()
            H2.remove_node(site)
            after = nx.dijkstra_path(H2, src, dst, weight="duree_h")
            a = ga.path_summary(H2, after)
        except nx.NetworkXNoPath:
            after, a = None, None

        info, viz = st.columns([1.3, 1], gap="large")
        with info:
            html(_compare(b, a, site in before))
            html('<div class="gc-field-group" style="margin-top:16px">Avant fermeture</div>'
                 + path_html(G, before, b["modes"], closed=site))
            if after:
                html('<div class="gc-field-group" style="margin-top:12px">Après fermeture (contournement)</div>'
                     + path_html(G, after, a["modes"]))
        with viz:
            paths = [(before, FAINT, "Avant")] + ([(after, WARNING, "Après fermeture")] if after else [])
            charts.show_figure(charts.draw_map(G, paths, highlight=[src, dst, site], removed=site,
                                               focus="Après fermeture" if after else None, figsize=(6.4, 6)))
            st.html(charts.map_legend(paths, removed=True, types=False))


def _bar(label, value, total, tone) -> str:
    pct = value / total * 100
    return (f'<div class="gc-tone-{tone}"><div class="gc-bar__top"><span>{esc(label)}</span>'
            f'<b>{value} / {total} · {pct:.1f} %</b></div><div class="gc-bar__track">'
            f'<div class="gc-bar__fill" style="width:{pct:.2f}%"></div></div></div>')


def _delta(after, before, unit, dec=1) -> str:
    d = after - before
    pct = f" ({d / before * 100:+.1f} %)" if before else ""
    sign = "+" if d > 0 else ""
    return f"{sign}{fmt(d, dec)} {unit}{pct}"


def _compare(b, a, impacted) -> str:
    def rows(s):
        return "".join(f'<div class="gc-compare__row"><span>{lbl}</span><b>{fmt(s[k], dec)} <small>{u}</small></b></div>'
                       for lbl, k, u, dec in (("Délai", "duree_h", "h", 2), ("Coût", "cout_eur", "€", 2),
                                              ("CO₂", "co2_kg", "kg", 2), ("Tronçons", "sauts", "", 0)))

    left = (f'<div class="gc-compare__side gc-tone-success"><div class="gc-compare__label">'
            f'<span class="gc-compare__title">Avant fermeture</span>{badge("Situation normale", "success", dot=True)}</div>'
            f'<div class="gc-compare__rows">{rows(b)}</div></div>')
    arrow = f'<div class="gc-compare__arrow">{icon("arrow-right")}</div>'
    if a is None:
        right = ('<div class="gc-compare__side gc-tone-danger"><div class="gc-compare__label">'
                 f'<span class="gc-compare__title">Après fermeture</span>{badge("Rupture", "danger", dot=True)}</div>'
                 '<div class="gc-compare__rows"><div class="gc-compare__row" style="color:var(--gc-danger)">'
                 'Plus aucun itinéraire après fermeture : client isolé.</div></div></div>')
    else:
        degraded = a["duree_h"] > b["duree_h"] + 1e-9
        tone, tag = ("warning", badge("Dégradation", "warning", dot=True)) if degraded else \
            ("success", badge("Non impacté" if not impacted else "Inchangé", "success", dot=True))
        right = (f'<div class="gc-compare__side gc-tone-{tone}"><div class="gc-compare__label">'
                 f'<span class="gc-compare__title">Après fermeture</span>{tag}</div>'
                 f'<div class="gc-compare__rows">{rows(a)}'
                 f'<div class="gc-compare__row" style="border-top:1px dashed var(--gc-border);padding-top:8px">'
                 f'<span>Écart de délai</span><b style="color:var(--tone)">{esc(_delta(a["duree_h"], b["duree_h"], "h", 2))}</b>'
                 f'</div></div></div>')
    return f'<div class="gc-compare">{left}{arrow}{right}</div>'
