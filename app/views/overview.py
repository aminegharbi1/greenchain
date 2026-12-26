"""Tableau de bord : indicateurs clés, analyses MongoDB et carte du réseau."""
from collections import Counter

import streamlit as st

from app.components import charts
from app.components.badges import badge
from app.components.cards import Kpi, card, empty_state, fmt, kpi_grid, page_header


def render(ctx) -> None:
    # Page « Tableau de bord ». Plan : 1) chiffres clés  2) graphiques MongoDB  3) carte + composition du réseau.
    G = ctx.G
    # Counter compte les occurrences : types = {"CLIENT": 400, "PLATEFORME": 40, ...} (nombre de sites par type)
    types = Counter(d.get("type") for _, d in G.nodes(data=True))
    # modes = nombre de tronçons par mode de transport, ex. {"ROUTE": ..., "RAIL": ...}
    # (*_ ignore origine, destination et clé ; d = attributs du tronçon)
    modes = Counter(d.get("mode") for *_, d in G.edges(data=True))
    # Tronçons « bas carbone » = rail + fluvial + maritime
    low_carbon = modes.get("RAIL", 0) + modes.get("FLUVIAL", 0) + modes.get("MARITIME", 0)
    n_hubs = len(ctx.hubs)

    page_header("Principal", "Tableau de bord",
                "Vue consolidée du réseau logistique, des commandes et de l'empreinte carbone du transport.",
                aside=badge(f"{fmt(G.number_of_nodes())} sites · {fmt(G.number_of_edges())} tronçons", "neutral", square=True))

    # ---- Indicateurs MongoDB (calculés via l'agrégation $facet existante) ----
    # Si MongoDB répond, on lance 2 agrégations de mongo/queries.py :
    #   P3 ($facet) -> facet = {"par_statut": [...], "incidents": [...], "par_mode": [...]}
    #   P2 ($lookup) -> regions = CO2 par région
    # Sinon facet et regions restent None et la page affiche « MongoDB hors ligne ».
    facet, regions = None, None
    if ctx.db is not None:
        from mongo.queries import p2_co2_par_region, p3_tableau_de_bord_facet
        with st.spinner("Agrégation des indicateurs MongoDB…"):
            facet = p3_tableau_de_bord_facet(ctx.db)[0]
            regions = p2_co2_par_region(ctx.db)

    # Chaque Kpi = une tuile chiffrée (titre, valeur, icône, couleur, petite ligne d'explication « meta »).
    # Les 4 premières viennent du graphe ; les 2 suivantes de MongoDB.
    kpis = [
        Kpi("Sites logistiques", fmt(G.number_of_nodes()), "sites", icon_name="map-pin", tone="green",
            meta=f"Hubs (entrepôts, plateformes, ports) : {fmt(n_hubs)}"),
        Kpi("Fournisseurs", fmt(len(ctx.fours)), icon_name="factory", tone="violet", meta="Points d'origine du réseau"),
        Kpi("Clients", fmt(len(ctx.clients)), icon_name="users", tone="info", meta="Points de livraison desservis"),
        Kpi("Tronçons de transport", fmt(G.number_of_edges()), icon_name="route", tone="neutral",
            meta=f"{low_carbon / max(G.number_of_edges(), 1):.0%} rail, fluvial ou maritime"),
    ]
    if facet is not None:
        # Totaux : on additionne le champ "n" (ou "co2") de chaque ligne renvoyée par l'agrégation.
        n_cmd = sum(x["n"] for x in facet["par_statut"])
        n_inc = sum(x["n"] for x in facet["incidents"])
        co2_kg = sum(x["co2"] for x in facet["par_mode"])
        kpis += [
            Kpi("Commandes", fmt(n_cmd), icon_name="package", tone="info",
                meta=f"Commandes avec incident : {fmt(n_inc)} ({n_inc / max(n_cmd, 1):.1%})"),
            Kpi("CO₂ transport estimé", fmt(co2_kg / 1000, 1), "t", icon_name="leaf", tone="green", accent=True,
                meta=f"{fmt(co2_kg / max(n_cmd, 1), 1)} kg par commande en moyenne"),
        ]
    else:
        kpis += [
            Kpi("Commandes", "—", icon_name="package", tone="muted", off=True, meta="MongoDB hors ligne"),
            Kpi("CO₂ transport estimé", "—", icon_name="leaf", tone="muted", off=True, meta="MongoDB hors ligne"),
        ]
    kpi_grid(kpis, min_width=165)

    # ---- Analyses commandes / CO2 ----
    # st.columns(2) crée 2 colonnes ; tout ce qui est écrit dans « with left: » s'affiche à gauche.
    # card(...) dessine un encadré avec un titre ; le contenu du « with » s'affiche dedans.
    left, right = st.columns(2, gap="medium")
    with left:
        with card("status", "Commandes par statut", "MongoDB · agrégation $facet (P3)", icon_name="package", tone="info"):
            if facet is not None:
                charts.chart(charts.orders_by_status(facet["par_statut"]))
            else:
                _offline()
    with right:
        with card("region", "Émissions de CO₂ par région", "MongoDB · agrégation $lookup clients (P2) · kg CO₂ estimés",
                  icon_name="leaf"):
            if regions:
                charts.chart(charts.co2_by_region(regions))
            elif facet is not None:
                empty_state("Aucune donnée", "L'agrégation n'a renvoyé aucune région.", icon_name="search")
            else:
                _offline()

    # ---- Carte + composition ----
    map_col, side_col = st.columns([1.65, 1], gap="medium")
    with map_col:
        with card("map", "Carte du réseau", f"{fmt(G.number_of_nodes())} sites positionnés par coordonnées GPS · "
                  "tronçon le plus rapide affiché par paire de sites", icon_name="map-pin"):
            charts.show_figure(charts.draw_map(G))
            st.html(charts.map_legend())
    with side_col:
        with card("composition", "Composition du réseau", "Nombre de sites par type", icon_name="layers", tone="violet"):
            charts.chart(charts.network_composition({t: types.get(t, 0) for t in
                                                     ("FOURNISSEUR", "PORT", "ENTREPOT", "PLATEFORME", "CLIENT")}))
        with card("modes", "CO₂ par mode de transport", "MongoDB · mode principal des commandes (P3)",
                  icon_name="route", tone="neutral"):
            if facet is not None and facet["par_mode"]:
                charts.chart(charts.co2_by_mode(facet["par_mode"]))
            else:
                _offline()


def _offline() -> None:
    empty_state("MongoDB hors ligne", "Indicateurs métier indisponibles. Démarrez les bases avec "
                "<code>docker compose up</code> puis cliquez sur <b>Actualiser</b>.", icon_name="database")
