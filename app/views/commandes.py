"""Gestion des commandes : voir, ajouter, modifier le statut, supprimer."""
import streamlit as st

from app.components.badges import badge
from app.components.cards import callout, card, empty_state, fmt, html, page_header, stats_html
from app.components.theme import MODES, ORDER_STATUS
from mongo import crud_commandes as crud
from neo4j_db.nettoyage import effacer_relations_commandes
from neo4j_db.sync_mongo_to_neo4j import main as synchroniser


def render(ctx) -> None:
    # Fonction appelée par dashboard.py. ctx.db = connexion MongoDB, ctx.drv = connexion Neo4j.
    commandes = crud.lire(ctx.db) if ctx.mongo_ok else []
    page_header("Gestion des données", "Gestion des commandes",
                "Consultez, ajoutez ou supprimez des commandes, et suivez leur statut.",
                aside=badge(f"{fmt(len(commandes))} commandes", "neutral", square=True))

    # Il faut les deux bases : sinon MongoDB et Neo4j ne contiendraient plus la même chose.
    if not (ctx.mongo_ok and ctx.neo4j_ok):
        empty_state("Base de données hors ligne", "MongoDB et Neo4j doivent être démarrés tous les deux. "
                    "Lancez-les, puis cliquez sur <b>Actualiser</b>.", tone="danger")
        return

    voir, ajouter, modifier, supprimer = st.tabs(["Voir", "Ajouter", "Modifier", "Supprimer"])
    with voir:
        _onglet_voir(ctx)
    with ajouter:
        _onglet_ajouter(ctx)
    with modifier:
        _onglet_modifier(ctx, commandes)
    with supprimer:
        _onglet_supprimer(ctx, commandes)


def _terminer(ctx, message):
    """Après un changement dans MongoDB : met Neo4j à jour, puis recharge la page avec un message."""
    try:
        effacer_relations_commandes(ctx.drv)
        synchroniser()
    except Exception:  # noqa: BLE001
        st.error(f"{message} dans MongoDB, mais Neo4j n'a pas pu être mis à jour. "
                 "Vérifiez Neo4j : il sera corrigé au prochain changement réussi.")
        return
    st.session_state["gc_flash"] = message  # affiché par la barre du haut après le rechargement
    st.rerun()


def _statut(code):
    """Texte lisible d'un statut : « LIVREE » -> « Livrée »."""
    return ORDER_STATUS[code][0]


def _nom(commande):
    """Texte affiché dans les listes déroulantes, ex. « CMD-00001 · CLI-120 · Expédiée »."""
    return f"{commande['commande_id']} · {commande['client_id']} · {_statut(commande['statut'])}"


def _onglet_voir(ctx):
    with card("cmd-voir", "Liste des commandes", "Recherchez par code, par client ou par produit", icon_name="layers"):
        recherche = st.text_input("Rechercher", placeholder="Exemple : CMD-00001, CLI-120 ou riz", key="gc_cmd_recherche")
        resultats = crud.lire(ctx.db, recherche)
        if not resultats:
            empty_state("Aucune commande trouvée", "Essayez un autre mot.", icon_name="search")
            return
        # Une ligne de tableau par commande, avec des titres lisibles
        lignes = [{"Code": c["commande_id"], "Client": c["client_id"], "Date": c["date_commande"],
                   "Statut": _statut(c["statut"]),
                   "Total (€)": c["montant_total"], "CO₂ estimé (kg)": c["transport"]["co2_estime_kg"],
                   "Produits": [f"{ligne['quantite']} × {ligne['libelle']}" for ligne in c["lignes"]]}
                  for c in resultats]
        st.dataframe(lignes, hide_index=True, width="stretch", column_config={
            "Date": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Total (€)": st.column_config.NumberColumn(format="%.2f"),
            "CO₂ estimé (kg)": st.column_config.NumberColumn(format="%.2f")})


def _onglet_ajouter(ctx):
    # Dictionnaires {code: document} pour remplir les listes et retrouver le produit choisi
    clients = {c["client_id"]: c for c in ctx.db.clients.find().sort("client_id", 1)}
    produits = {p["sku"]: p for p in ctx.db.produits.find().sort("sku", 1)}
    # Le numéro change après chaque ajout réussi : Streamlit affiche alors des champs neufs.
    numero = st.session_state.get("gc_cmd_numero", 0)
    with card("cmd-ajouter", "Ajouter une commande", "Un seul produit par commande ; le total est calculé automatiquement",
              icon_name="layers"):
        if not (clients and produits):
            empty_state("Ajout impossible", "Il faut au moins un client et un produit.", icon_name="package")
            return
        # Pas de st.form ici : le total et le CO₂ doivent se mettre à jour à chaque changement.
        gauche, droite = st.columns(2, gap="medium")
        client_id = gauche.selectbox("Client", list(clients), key=f"gc_cmd_client_{numero}",
                                     format_func=lambda code: f"{code} · {clients[code]['nom']}")
        sku = droite.selectbox("Produit", list(produits), key=f"gc_cmd_produit_{numero}",
                               format_func=lambda code: f"{code} · {produits[code]['libelle']}")
        quantite = gauche.number_input("Quantité", min_value=1, max_value=100000, value=1, key=f"gc_cmd_qte_{numero}")
        mode = droite.selectbox("Mode de transport", list(crud.FACTEURS_CO2), key=f"gc_cmd_mode_{numero}",
                                format_func=lambda code: MODES[code][0])
        total, poids, co2 = crud.calculer(produits[sku], quantite, mode)
        html(stats_html([("Total", fmt(total, 2), "€"), ("Poids", fmt(poids, 2), "kg"),
                         ("CO₂ estimé", fmt(co2, 2), "kg")]))
        if st.button("Ajouter la commande", type="primary", icon=":material/add:"):
            try:
                commande_id = crud.creer(ctx.db, client_id, sku, quantite, mode)
            except Exception as erreur:  # noqa: BLE001
                st.error(f"Ajout impossible. {erreur}")
                return
            st.session_state["gc_cmd_numero"] = numero + 1
            _terminer(ctx, f"Commande {commande_id} ajoutée")


def _onglet_modifier(ctx, commandes):
    # On propose seulement les commandes qui peuvent encore changer.
    ouvertes = {c["commande_id"]: c for c in commandes if c["statut"] not in crud.STATUTS_FINAUX}
    with card("cmd-modifier", "Modifier le statut", "Une commande ne revient pas en arrière ; livrée ou annulée, elle ne change plus",
              icon_name="layers"):
        if not ouvertes:
            empty_state("Aucune commande à modifier", "Toutes les commandes sont livrées ou annulées.", icon_name="check")
            return
        commande_id = st.selectbox("Commande à modifier", list(ouvertes), key="gc_cmd_modif",
                                   format_func=lambda code: _nom(ouvertes[code]))
        actuel = ouvertes[commande_id]["statut"]
        choix = crud.statuts_suivants(actuel)  # une commande ne revient jamais en arrière
        statut = st.selectbox("Nouveau statut", choix, index=None, placeholder="Choisissez un statut",
                              format_func=_statut, key=f"gc_cmd_statut_{commande_id}_{actuel}")
        a_l_heure = False
        if statut == "LIVREE":
            a_l_heure = st.checkbox("Livrée à l'heure", value=True, key=f"gc_cmd_heure_{commande_id}")
        if statut in crud.STATUTS_FINAUX:
            callout("Ce statut est définitif : la commande ne pourra plus changer.", tone="warning", icon_name="alert")
        if st.button("Enregistrer", type="primary", icon=":material/save:", disabled=statut is None):
            try:
                crud.modifier(ctx.db, commande_id, statut, a_l_heure)
            except Exception as erreur:  # noqa: BLE001
                st.error(f"Modification impossible. {erreur}")
                return
            _terminer(ctx, f"Commande {commande_id} : statut {_statut(statut)}")


def _onglet_supprimer(ctx, commandes):
    par_code = {c["commande_id"]: c for c in commandes}
    with card("cmd-supprimer", "Supprimer une commande", "La commande est effacée définitivement",
              icon_name="alert", tone="danger"):
        if not commandes:
            empty_state("Aucune commande", "Il n'y a rien à supprimer.", icon_name="layers")
            return
        commande_id = st.selectbox("Commande à supprimer", list(par_code), key="gc_cmd_suppr",
                                   format_func=lambda code: _nom(par_code[code]))
        confirme = st.checkbox(f"Je confirme la suppression définitive de {commande_id}", key=f"gc_cmd_ok_{commande_id}")
        # Le bouton reste désactivé (disabled) tant que la case n'est pas cochée.
        with st.container(key="gc-danger-commande"):
            clic = st.button("Supprimer la commande", icon=":material/delete:", disabled=not confirme)
        if clic:
            try:
                crud.supprimer(ctx.db, commande_id)
            except Exception as erreur:  # noqa: BLE001
                st.error(str(erreur))
                return
            _terminer(ctx, f"Commande {commande_id} supprimée")
