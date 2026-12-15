"""Visualisations : carte du réseau (Matplotlib + NetworkX) et graphiques analytiques (Altair, fourni avec Streamlit)."""
import math

import altair as alt
import matplotlib
import networkx as nx
import pandas as pd
import streamlit as st

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from analytics import graph_algorithms as ga  # noqa: E402
from app.components.badges import esc  # noqa: E402
from app.components.theme import (BORDER, DANGER, FAINT, INK, MUTED, NODE_TYPES, ORDER_STATUS,  # noqa: E402
                                  PRIMARY, SUBTLE)

FONT = "Inter, Segoe UI, system-ui, sans-serif"
# Format français des nombres dans les graphiques Vega-Lite (espace fine insécable, virgule décimale)
LOCALE = {"number": {"decimal": ",", "thousands": "\u202f", "grouping": [3], "currency": ["", "\u00a0€"]}}


# ---------------------------------------------------------------------------
# Carte du réseau
# ---------------------------------------------------------------------------
def draw_map(G, paths=None, highlight=None, removed=None, bc=None, focus=None, figsize=(7.6, 6.6)):
    """Carte du réseau.

    paths : liste de (chemin, couleur, libellé) ; focus : libellé de l'itinéraire mis en avant (les autres sont atténués).
    bc : betweenness par site (taille des nœuds) ; removed : site fermé (croix rouge).
    """
    H = ga.collapse(G, "duree_h")
    pos = {n: (d["lon"], d["lat"]) for n, d in H.nodes(data=True)}
    fig, ax = plt.subplots(figsize=figsize)
    dim = bool(paths) or removed is not None

    nx.draw_networkx_edges(H, pos, ax=ax, edge_color=BORDER, width=0.45, arrows=False, alpha=0.9)

    for t, (_label, color) in NODE_TYPES.items():
        ns = [n for n, d in H.nodes(data=True) if d.get("type") == t]
        if not ns:
            continue
        base = 10 if t == "CLIENT" else 22
        size = [base + (1500 * bc.get(n, 0) if bc else 0) for n in ns]
        nx.draw_networkx_nodes(H, pos, nodelist=ns, node_color=color, node_size=size, ax=ax,
                               edgecolors="white", linewidths=0.6, alpha=0.55 if dim else 0.95)

    ordered = sorted(paths or [], key=lambda p: p[2] == focus)  # l'itinéraire mis en avant est dessiné en dernier
    for p, color, lab in ordered:
        edges = list(zip(p, p[1:]))
        strong = focus is None or lab == focus
        width = 3.0 if strong else 1.6
        nx.draw_networkx_edges(H, pos, edgelist=edges, edge_color="white", width=width + 2.6, ax=ax, arrows=False)
        nx.draw_networkx_edges(H, pos, edgelist=edges, edge_color=color, width=width, ax=ax, arrows=True,
                               arrowstyle="-|>", arrowsize=9 if strong else 6, alpha=1 if strong else 0.55,
                               node_size=30)
        nx.draw_networkx_nodes(H, pos, nodelist=p[1:-1], node_color="white", edgecolors=color,
                               linewidths=1.2 if strong else 0.8, node_size=22 if strong else 12, ax=ax)

    if bc:
        top = [n for n in (highlight or []) if n in pos]
        nx.draw_networkx_nodes(H, pos, nodelist=top, node_color="none", edgecolors=INK, linewidths=1.1,
                               node_size=[1500 * bc.get(n, 0) + 70 for n in top], ax=ax)

    if removed:
        x, y = pos[removed]
        ax.scatter([x], [y], s=520, color=DANGER, alpha=0.12, zorder=5, linewidths=0)
        ax.scatter([x], [y], s=150, marker="X", color=DANGER, edgecolors="white", linewidths=1.2, zorder=6)

    offsets = [(7, 7), (7, -15), (-52, 7), (-52, -15)]  # évite la superposition de sites voisins (même ville)
    for i, n in enumerate(n for n in highlight or [] if n in pos):
        ax.annotate(n, pos[n], xytext=offsets[i % len(offsets)], textcoords="offset points", fontsize=7.4,
                    fontweight="semibold", color=INK, zorder=7,
                    bbox=dict(boxstyle="round,pad=0.28", fc="white", ec=BORDER, lw=0.7, alpha=0.95))

    lat0 = sum(y for _, y in pos.values()) / max(len(pos), 1)
    ax.set_aspect(1 / math.cos(math.radians(lat0)))  # projection équirectangulaire locale (France)
    ax.set_axis_off()
    fig.tight_layout(pad=0.3)
    return fig


def show_figure(fig) -> None:
    st.pyplot(fig, width="stretch")
    plt.close(fig)


def map_legend(paths=None, removed=False, sized=False, types=True) -> str:
    """Légende HTML de la carte (plus lisible qu'une légende Matplotlib)."""
    items = []
    if types:
        items += [f'<span><i style="background:{c}"></i>{esc(lbl)}</span>' for lbl, c in NODE_TYPES.values()]
    items += [f'<span><i class="line" style="background:{c}"></i>{esc(lbl)}</span>' for _, c, lbl in paths or []]
    if removed:
        items.append(f'<span><i style="background:{DANGER};border-radius:2px"></i>Site fermé</span>')
    if sized:
        items.append(f'<span><i style="background:transparent;border:1.5px solid {INK}"></i>'
                     'Taille proportionnelle à la betweenness</span>')
    return '<div class="gc-legend">' + "".join(items) + "</div>"


# ---------------------------------------------------------------------------
# Graphiques Altair
# ---------------------------------------------------------------------------
def _style(chart, height):
    return (chart.properties(height=height)
            .configure(font=FONT, background="transparent", locale=LOCALE, padding={"left": 16, "right": 6})
            .configure_view(stroke=None)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, labelFontSize=11, titleFontSize=11,
                            titleFontWeight=500, gridColor=SUBTLE, domainColor=BORDER, tickColor=BORDER,
                            labelPadding=6)
            .configure_legend(labelColor=MUTED, titleColor=MUTED, labelFontSize=11, orient="bottom",
                              symbolType="circle"))


def _height(n, row=36, minimum=150):
    return max(minimum, n * row)


def hbar(df: pd.DataFrame, cat: str, val: str, *, color=PRIMARY, color_field=None, color_map=None,
         val_title="", fmt=",.0f", tooltip=None, sort="-x", label_fmt=None):
    """Barres horizontales triées avec étiquettes de valeur."""
    enc_color = alt.value(color)
    if color_field and color_map:
        enc_color = alt.Color(f"{color_field}:N", scale=alt.Scale(domain=list(color_map), range=list(color_map.values())),
                              legend=None)
    base = alt.Chart(df).encode(
        y=alt.Y(f"{cat}:N", sort=sort, title=None, axis=alt.Axis(labelLimit=180, ticks=False, domain=False, labelOverlap=False)),
        x=alt.X(f"{val}:Q", title=val_title, axis=alt.Axis(format=fmt, grid=True, tickCount=5),
                scale=alt.Scale(domainMax=float(df[val].max()) * 1.14, nice=False)),
        tooltip=tooltip or [alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=fmt)],
    )
    bars = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.62}).encode(color=enc_color)
    labels = base.mark_text(align="left", dx=5, fontSize=11, color=INK, fontWeight=500).encode(
        text=alt.Text(f"{val}:Q", format=label_fmt or fmt))
    return _style(bars + labels, _height(len(df)))


def orders_by_status(par_statut: list) -> alt.Chart:
    df = pd.DataFrame(par_statut).rename(columns={"_id": "code", "n": "commandes"})
    df["statut"] = df["code"].map(lambda c: ORDER_STATUS.get(c, (c, FAINT))[0])
    df["part"] = df["commandes"] / df["commandes"].sum()
    cmap = {ORDER_STATUS.get(c, (c, FAINT))[0]: ORDER_STATUS.get(c, (c, FAINT))[1] for c in df["code"]}
    return hbar(df, "statut", "commandes", color_field="statut", color_map=cmap, val_title="Nombre de commandes",
                tooltip=[alt.Tooltip("statut:N", title="Statut"), alt.Tooltip("commandes:Q", title="Commandes", format=",.0f"),
                         alt.Tooltip("part:Q", title="Part", format=".1%")])


def co2_by_region(rows: list) -> alt.Chart:
    df = pd.DataFrame(rows)
    df["co2_t"] = df["co2_kg"] / 1000
    tips = [alt.Tooltip("region:N", title="Région"), alt.Tooltip("co2_kg:Q", title="CO₂ (kg)", format=",.1f")]
    if "commandes" in df:
        tips.append(alt.Tooltip("commandes:Q", title="Commandes", format=",.0f"))
    if "taux_ponctualite" in df:
        tips.append(alt.Tooltip("taux_ponctualite:Q", title="Ponctualité (%)", format=".1f"))
    return hbar(df, "region", "co2_kg", color=PRIMARY, val_title="CO₂ estimé (kg)", tooltip=tips, fmt=",.0f")


def co2_by_mode(par_mode: list) -> alt.Chart:
    from app.components.theme import MODES
    df = pd.DataFrame(par_mode).rename(columns={"_id": "code", "n": "commandes"})
    df["mode"] = df["code"].map(lambda m: MODES.get(m, (str(m).capitalize(), ""))[0])
    df["co2_kg"] = df["co2"]
    cmap = {"Route": "#64748B", "Rail": "#2563EB", "Fluvial": "#7C3AED", "Maritime": "#059669"}
    cmap = {m: cmap.get(m, FAINT) for m in df["mode"]}
    return hbar(df, "mode", "co2_kg", color_field="mode", color_map=cmap, val_title="CO₂ estimé (kg)",
                tooltip=[alt.Tooltip("mode:N", title="Mode principal"), alt.Tooltip("commandes:Q", title="Commandes"),
                         alt.Tooltip("co2_kg:Q", title="CO₂ (kg)", format=",.1f")])


def network_composition(counts: dict) -> alt.Chart:
    df = pd.DataFrame([{"type": NODE_TYPES[t][0], "sites": n} for t, n in counts.items() if t in NODE_TYPES])
    cmap = {lbl: c for lbl, c in NODE_TYPES.values()}
    return hbar(df, "type", "sites", color_field="type", color_map=cmap, val_title="Nombre de sites",
                tooltip=[alt.Tooltip("type:N", title="Type"), alt.Tooltip("sites:Q", title="Sites")])


def centrality_panel(top: list, field: str, title: str, color: str, show_labels: bool = True) -> alt.Chart:
    """Une mesure de centralité pour le top 10 (ordre des sites identique entre panneaux)."""
    df = pd.DataFrame(top)
    order = list(df["site_id"])
    axis = alt.Axis(ticks=False, domain=False, labelFontWeight=500, labelOverlap=False) if show_labels else None
    base = alt.Chart(df).encode(
        y=alt.Y("site_id:N", sort=order, title=None, axis=axis),
        x=alt.X(f"{field}:Q", title=title, axis=alt.Axis(format=".3f", grid=True, tickCount=4),
                scale=alt.Scale(domainMax=float(df[field].max()) * 1.16, nice=False)),
        tooltip=[alt.Tooltip("site_id:N", title="Site"), alt.Tooltip("ville:N", title="Ville"),
                 alt.Tooltip("betweenness:Q", title="Betweenness", format=".4f"),
                 alt.Tooltip("degre:Q", title="Degré", format=".4f"), alt.Tooltip("rang_degre:Q", title="Rang degré")])
    bars = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.6}, color=color)
    labels = base.mark_text(align="left", dx=4, fontSize=10.5, color=INK).encode(text=alt.Text(f"{field}:Q", format=".3f"))
    return _style(bars + labels, _height(len(df), 32))


def chart(c) -> None:
    st.altair_chart(c, width="stretch")
