"""Optimisation des itinéraires : Dijkstra multicritère + alternatives de Yen."""
import networkx as nx
import pandas as pd
import streamlit as st

from analytics import graph_algorithms as ga
from app.components import charts
from app.components.badges import badge, esc, mode_badges
from app.components.cards import card, empty_state, fmt, html, page_header, panel, stats_html
from app.components.icons import icon
from app.components.theme import CRITERIA, MODES, NODE_TYPES
from app.core import site_label

# Clé sous laquelle le dernier résultat est gardé dans st.session_state (la mémoire de la session),
# pour ne pas relancer Dijkstra et Yen à chaque clic.
RES_KEY = "gc_res_routes"
FOCUS_OPTIONS = ["score", "cout_eur", "duree_h", "co2_kg"]
CARD_TITLES = {"cout_eur": "Coût minimal", "duree_h": "Délai minimal", "co2_kg": "CO₂ minimal",
               "score": "Meilleur score composite"}
METRICS = [("cout_eur", "Coût", "€", 2), ("duree_h", "Délai", "h", 2), ("co2_kg", "CO₂", "kg", 2)]


def _compute(G, params):
    # Le calcul de la page : tout le travail est fait par analytics/graph_algorithms.py (importé sous le nom ga).
    src, dst, wc, wd, wco2, k = params
    # 1) recalcule le score composite avec les poids choisis par l'utilisateur
    ga.add_composite_weight(G, wc, wd, wco2)
    try:
        res = ga.dijkstra_multicritere(G, src, dst)               # 2) un meilleur chemin par critère
        yen = ga.yen_alternatives(G, src, dst, "score", int(k))   # 3) k alternatives selon le score
        return {"params": params, "res": res, "yen": yen, "error": None}
    except nx.NetworkXNoPath:
        return {"params": params, "res": None, "yen": None, "error": "Aucun itinéraire entre ces deux sites."}


def render(ctx) -> None:
    G = ctx.G
    page_header("Intelligence logistique", "Optimisation des itinéraires",
                "Itinéraire optimal pour chaque critère (Dijkstra) et meilleures alternatives selon le score composite (Yen).",
                aside=badge("Dijkstra", "green", square=True) + badge("Yen · k plus courts chemins", "info", square=True))

    # Dernier résultat calculé (None à la première visite). Ses paramètres servent de valeurs par défaut au formulaire.
    stored = st.session_state.get(RES_KEY)
    default_dst = "CLI-100" if "CLI-100" in ctx.clients else ctx.clients[0]
    d_src, d_dst, d_wc, d_wd, d_wco2, d_k = stored["params"] if stored else (ctx.fours[0], default_dst, 0.33, 0.33, 0.34, 5)

    cfg_col, map_col = st.columns([1, 2.25], gap="medium")
    with cfg_col:
        with panel("routes", "Paramètres", "Origine, destination et pondération des critères", icon_name="target"):
            with st.form("gc-routes-form", border=False):
                html('<div class="gc-field-group">Trajet</div>')
                src = st.selectbox("Origine (fournisseur)", ctx.fours, index=ctx.fours.index(d_src),
                                   format_func=lambda n: site_label(G, n))
                dst = st.selectbox("Destination (client)", ctx.clients, index=ctx.clients.index(d_dst),
                                   format_func=lambda n: site_label(G, n))
                html('<div class="gc-field-group">Poids du score composite</div>')
                wc = st.slider("Poids coût", 0.0, 1.0, d_wc)
                wd = st.slider("Poids délai", 0.0, 1.0, d_wd)
                wco2 = st.slider("Poids CO₂", 0.0, 1.0, d_wco2)
                st.caption("Score composite = moyenne pondérée des critères normalisés par leur moyenne sur le réseau.")
                k = st.number_input("Alternatives (Yen)", 1, 10, d_k)
                submitted = st.form_submit_button("Calculer les itinéraires", type="primary", icon=":material/route:",
                                                  width="stretch")
            _weights_bar(d_wc, d_wd, d_wco2)

    # On recalcule seulement à la première visite, ou si l'utilisateur a cliqué sur le bouton
    # avec des paramètres différents. Sinon on réaffiche le résultat gardé en mémoire.
    params = (src, dst, wc, wd, wco2, int(k))
    if stored is None or (submitted and params != stored["params"]):
        with st.spinner("Calcul des itinéraires (Dijkstra, Yen)…"):
            stored = _compute(G, params)
        st.session_state[RES_KEY] = stored
        if submitted:
            st.toast("Itinéraires recalculés", icon=":material/check_circle:")
            st.rerun()  # met à jour la barre de pondération avec les nouveaux paramètres

    res, yen = stored["res"], stored["yen"]
    src, dst = stored["params"][0], stored["params"][1]

    with map_col:
        with card("routes-map", "Carte des itinéraires", f"{site_label(G, src)}  →  {site_label(G, dst)}",
                  icon_name="map-pin"):
            if res is None:
                empty_state("Aucun itinéraire", esc(stored["error"]), icon_name="link-off", tone="danger")
            else:
                focus = st.segmented_control("Itinéraire mis en avant", FOCUS_OPTIONS, default="score",
                                             format_func=lambda c: CRITERIA[c][0], key="gc_routes_focus",
                                             label_visibility="collapsed") or "score"
                paths = [(res[c]["chemin"], CRITERIA[c][1], CRITERIA[c][0]) for c in ("cout_eur", "duree_h", "co2_kg", "score")]
                charts.show_figure(charts.draw_map(G, paths, highlight=[src, dst], focus=CRITERIA[focus][0],
                                                   figsize=(8.4, 6.4)))
                st.html(charts.map_legend(paths, types=True))

    if res is None:
        return

    # ---- Résultats par critère ----
    # res = {"cout_eur": {...}, "duree_h": {...}, "co2_kg": {...}, "score": {...}, "sauts_bfs": {...}}
    # Chaque valeur contient : chemin, sauts, modes, cout_eur, duree_h, co2_kg, distance_km...
    html(_route_cards(res, focus))

    rec = res[focus]
    with card("routes-rec", f"Itinéraire recommandé · {CRITERIA[focus][0]}",
              f"{rec['sauts']} tronçons · calculé en {fmt(rec.get('temps_calcul_ms'), 2)} ms · "
              f"validation Bellman-Ford : {'conforme' if rec.get('validation_bellman_ford') else 'écart détecté'}",
              icon_name="route", aside=mode_badges(rec["modes"])):
        html(stats_html([("Coût total", fmt(rec["cout_eur"], 2), "€"), ("Durée totale", fmt(rec["duree_h"], 1), "h"),
                         ("Émissions CO₂", fmt(rec["co2_kg"], 1), "kg"), ("Tronçons", rec["sauts"], ""),
                         ("Distance", fmt(rec["distance_km"], 0), "km")]))
        html('<div style="height:12px"></div>' + _path_html(G, rec["chemin"], rec["modes"]))

    left, right = st.columns([1.35, 1], gap="medium")
    with left:
        with card("routes-dij", "Dijkstra : un itinéraire optimal par critère",
                  "Meilleure valeur de chaque colonne surlignée", icon_name="target"):
            rows = [{"Critère optimisé": CRITERIA[kk][0], "Coût (€)": v["cout_eur"], "Délai (h)": v["duree_h"],
                     "CO2 (kg)": v["co2_kg"], "Sauts": v["sauts"], "Modes": " / ".join(sorted(set(v["modes"]))),
                     "Étapes": " → ".join(v["chemin"])} for kk, v in res.items()]
            _table(pd.DataFrame(rows), ["Coût (€)", "Délai (h)", "CO2 (kg)", "Sauts"])
    with right:
        with card("routes-yen", f"Yen : {len(yen)} meilleures alternatives", "Classées par score composite",
                  icon_name="shuffle", tone="info"):
            df = pd.DataFrame([{"#": i, "Coût (€)": y["cout_eur"], "Délai (h)": y["duree_h"], "CO2 (kg)": y["co2_kg"],
                                "Sauts": y["sauts"], "Via": " → ".join(y["chemin"][1:-1])} for i, y in enumerate(yen, 1)])
            _table(df, ["Coût (€)", "Délai (h)", "CO2 (kg)"])


# ---------------------------------------------------------------------------
# Les fonctions ci-dessous ne font que de l'affichage : elles fabriquent du HTML (cartes, barres, étapes).
# Aucune n'influence le calcul des itinéraires.
def _weights_bar(wc, wd, wco2) -> None:
    total = (wc + wd + wco2) or 1
    parts = [("Coût", wc, CRITERIA["cout_eur"][1]), ("Délai", wd, CRITERIA["duree_h"][1]),
             ("CO₂", wco2, CRITERIA["co2_kg"][1])]
    bar = "".join(f'<span style="width:{w / total * 100:.1f}%;background:{c}"></span>' for _, w, c in parts)
    legend = "".join(f'<span><i style="background:{c}"></i>{esc(n)} {w / total:.0%}</span>' for n, w, c in parts)
    html(f'<div style="margin-top:12px"><div class="gc-field-group">Répartition appliquée</div>'
         f'<div class="gc-weights">{bar}</div><div class="gc-weights-legend">{legend}</div></div>')


def _route_cards(res, focus) -> str:
    keys = ["cout_eur", "duree_h", "co2_kg", "score"]
    best = {m: min(res[k][m] for k in keys) for m, *_ in METRICS}
    out = []
    for k in keys:
        v = res[k]
        color = CRITERIA[k][1]
        cells = []
        for m, label, unit, dec in METRICS:
            is_best = abs(v[m] - best[m]) < 1e-9
            mark = f'<span class="gc-route__best" title="Meilleure valeur">{icon("check-circle")}</span>' if is_best else ""
            cells.append(f'<div><div class="gc-route__k">{label}</div><div class="gc-route__v{" is-best" if is_best else ""}">'
                         f'{fmt(v[m], 1)}<small>{unit}</small>{mark}</div></div>')
        cells.append(f'<div><div class="gc-route__k">Tronçons</div><div class="gc-route__v">{v["sauts"]}</div></div>')
        tag = badge("Mis en avant", "green") if k == focus else ""
        out.append(f'<div class="gc-route{" gc-route--focus" if k == focus else ""}" style="--route-color:{color}">'
                   f'<div class="gc-route__head"><div class="gc-route__name"><span class="gc-route__swatch"></span>'
                   f'{esc(CARD_TITLES[k])}</div>{tag}</div>'
                   f'<div class="gc-route__rows">{"".join(cells)}</div>'
                   f'<div class="gc-route__foot">{mode_badges(v["modes"])}</div></div>')
    return '<div class="gc-route-grid">' + "".join(out) + "</div>"


def _path_html(G, path, modes, closed=None) -> str:
    parts = []
    for i, n in enumerate(path):
        t = G.nodes[n].get("type")
        color = NODE_TYPES.get(t, ("", "#94A3B8"))[1]
        cls = "gc-path__stop"
        if n == closed:
            cls += " gc-path__stop--closed"
        elif i in (0, len(path) - 1):
            cls += " gc-path__stop--end"
        ville = G.nodes[n].get("ville") or ""
        parts.append(f'<span class="{cls}" title="{esc(ville)}" style="animation-delay:{min(i, 14) * 25}ms">'
                     f'<span class="gc-path__type" style="background:{color}"></span>{esc(n)}</span>')
        if i < len(modes):
            parts.append(f'<span class="gc-path__leg">{esc(MODES.get(modes[i], (modes[i],))[0].upper())}'
                         f'{icon("arrow-right")}</span>')
    return '<div class="gc-path">' + "".join(parts) + "</div>"


def _table(df: pd.DataFrame, best_cols: list) -> None:
    """Tableau formaté (milliers, décimales) avec la meilleure valeur (minimum) de chaque colonne surlignée."""
    def hl(col):
        m = col.min()
        return ["background-color:#ECFDF5;color:#064E3B;font-weight:600" if v == m else "" for v in col]

    fmts = {c: (lambda x: fmt(x, 2)) for c in ("Coût (€)", "Délai (h)", "CO2 (kg)") if c in df}
    st.dataframe(df.style.apply(hl, subset=best_cols).format(fmts), hide_index=True, width="stretch")


path_html = _path_html  # réutilisé par la page de simulation
