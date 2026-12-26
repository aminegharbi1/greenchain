"""Sites critiques : betweenness centrality comparée à la centralité de degré."""
import pandas as pd
import streamlit as st

from app.components import charts
from app.components.badges import badge
from app.components.cards import Kpi, callout, card, fmt, kpi_grid, page_header
from app.components.theme import NODE_TYPES, PRIMARY
from app.core import centralites_cached


def render(ctx) -> None:
    G = ctx.G
    page_header("Intelligence logistique", "Sites critiques",
                "Identification des points de passage obligés du réseau et comparaison avec la centralité de degré.",
                aside=badge("Betweenness pondérée par le délai", "green", square=True))

    callout("La betweenness d'un site mesure la part des plus courts chemins (pondérés par le délai) qui passent par lui. "
            "Un site à forte betweenness est un <b>point de passage obligé</b> : sa défaillance dégrade beaucoup "
            "d'itinéraires.", tone="info", icon_name="info")

    # cent = résultat de ga.centralites() (voir analytics/graph_algorithms.py), gardé en cache.
    # top = liste des 10 sites les plus critiques ; lead = le n°1.
    with st.spinner("Calcul des centralités…"):
        cent = centralites_cached()
    approx = cent["approximation_k100"]
    top = cent["top_betweenness"]
    lead = top[0]

    kpi_grid([
        Kpi("Site le plus critique", lead["site_id"], icon_name="target", tone="danger", accent=True,
            meta=f"{NODE_TYPES.get(lead['type'], (lead['type'],))[0]} · {lead['ville']} · betweenness {lead['betweenness']:.4f}"),
        Kpi("Corrélation de Spearman betweenness / degré", fmt(cent["spearman_betweenness_degre"], 3), icon_name="activity",
            tone="info", meta="Rang de betweenness vs rang de degré, sur tous les sites"),
        Kpi("Sites communs aux deux top 10", f"{cent['recouvrement_top10']} / 10", icon_name="layers", tone="violet",
            meta="Recouvrement des classements betweenness et degré"),
        Kpi("Approximation k=100 : top 10 retrouvé", f"{approx['recouvrement_top10']} / 10", icon_name="zap", tone="green",
            meta=f"Exact : {fmt(approx['temps_exact_ms'])} ms · approché : {fmt(approx['temps_approx_ms'])} ms"),
    ], min_width=220)

    left, right = st.columns([1.35, 1], gap="medium")
    with left:
        with card("crit-rank", "Classement des sites critiques", "Top 10 par betweenness centrality",
                  icon_name="hub", tone="danger"):
            # On transforme la liste en tableau pandas, puis on renomme/choisit les colonnes à afficher.
            df = pd.DataFrame(top)
            view = pd.DataFrame({
                "Rang": range(1, len(df) + 1),
                "Site": df["site_id"],
                "Type": df["type"].map(lambda t: NODE_TYPES.get(t, (t,))[0]),
                "Ville": df["ville"],
                "Betweenness": df["betweenness"],
                "Degré": df["degre"],
                "Rang degré": df["rang_degre"],
                "Top 10 degré": df["rang_degre"] <= 10,
            })
            st.dataframe(view, hide_index=True, width="stretch", column_config={
                "Rang": st.column_config.NumberColumn(width=52, format="#%d"),
                "Site": st.column_config.TextColumn(width=78),
                "Type": st.column_config.TextColumn(width=88),
                "Ville": st.column_config.TextColumn(width=110),
                "Betweenness": st.column_config.ProgressColumn(format="%.4f", min_value=0,
                                                               max_value=float(df["betweenness"].max()), width=150),
                "Degré": st.column_config.NumberColumn(format="%.4f", width=70),
                "Rang degré": st.column_config.NumberColumn(format="%d", width=80, help="Position du site dans le classement par degré"),
                "Top 10 degré": st.column_config.CheckboxColumn(width=90, help="Le site figure aussi dans le top 10 par degré"),
            })
            st.caption("Les sites absents du top 10 par degré sont critiques par leur position, pas par leur nombre de connexions.")
    with right:
        with card("crit-map", "Carte des sites critiques", "Taille des nœuds proportionnelle à la betweenness · top 5 annotés",
                  icon_name="map-pin"):
            charts.show_figure(charts.draw_map(G, bc=cent["_bc"], highlight=list(df["site_id"][:5]), figsize=(7, 6.2)))
            st.html(charts.map_legend(sized=True))

    with card("crit-compare", "Betweenness vs degré", "Mêmes sites, même ordre : une barre de degré courte signale un site "
              "critique malgré peu de connexions", icon_name="activity", tone="info"):
        a, b = st.columns(2, gap="large")
        with a:
            charts.chart(charts.centrality_panel(top, "betweenness", "Betweenness centrality", PRIMARY))
        with b:
            charts.chart(charts.centrality_panel(top, "degre", "Degree centrality", "#94A3B8"))

    with st.expander("Top 10 par centralité de degré"):
        st.dataframe(pd.DataFrame(cent["top_degre"]).rename(columns={"site_id": "Site", "degre": "Degré",
                                                                       "betweenness": "Betweenness"}),
                     hide_index=True, width="stretch")
