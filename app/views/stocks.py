"""Gestion des stocks : voir, ajouter, modifier, supprimer."""
import streamlit as st

from app.components.badges import badge
from app.components.cards import card, empty_state, fmt, page_header
from mongo import crud_stocks as crud
from neo4j_db.nettoyage import effacer_stocks_supprimes
from neo4j_db.sync_mongo_to_neo4j import main as synchroniser


def render(ctx) -> None:
    # Fonction appelée par dashboard.py. ctx.db = connexion MongoDB, ctx.drv = connexion Neo4j.
    stocks = crud.lire(ctx.db) if ctx.mongo_ok else []
    page_header("Gestion des données", "Gestion des stocks",
                "Consultez, ajoutez, modifiez ou supprimez les produits stockés dans les entrepôts.",
                aside=badge(f"{fmt(len(stocks))} stocks", "neutral", square=True))

    # Il faut les deux bases : sinon MongoDB et Neo4j ne contiendraient plus la même chose.
    if not (ctx.mongo_ok and ctx.neo4j_ok):
        empty_state("Base de données hors ligne", "MongoDB et Neo4j doivent être démarrés tous les deux. "
                    "Lancez-les, puis cliquez sur <b>Actualiser</b>.", tone="danger")
        return

    # Dictionnaires {code: nom lisible}, utilisés par les 4 onglets
    entrepots = {s["site_id"]: s["ville"] for s in ctx.db.sites.find({"type": "ENTREPOT"}).sort("site_id", 1)}
    produits = {p["sku"]: p["libelle"] for p in ctx.db.produits.find().sort("sku", 1)}
    # Texte affiché dans les listes, ex. {"STK-ENT-001-SKU-0096": "ENT-001 · Paris · SKU-0096 · Riz"}
    noms = {s["stock_id"]: f"{s['site_id']} · {entrepots[s['site_id']]} · {s['sku']} · {produits[s['sku']]}"
            for s in stocks}

    voir, ajouter, modifier, supprimer = st.tabs(["Voir", "Ajouter", "Modifier", "Supprimer"])
    with voir:
        _onglet_voir(ctx, entrepots, produits)
    with ajouter:
        _onglet_ajouter(ctx, stocks, entrepots, produits)
    with modifier:
        _onglet_modifier(ctx, stocks, noms)
    with supprimer:
        _onglet_supprimer(ctx, noms)


def _terminer(ctx, message):
    """Après un changement dans MongoDB : met Neo4j à jour, puis recharge la page avec un message."""
    try:
        effacer_stocks_supprimes(ctx.db, ctx.drv)
        synchroniser()
    except Exception:  # noqa: BLE001
        st.error(f"{message} dans MongoDB, mais Neo4j n'a pas pu être mis à jour. "
                 "Vérifiez Neo4j : il sera corrigé au prochain changement réussi.")
        return
    st.session_state["gc_flash"] = message  # affiché par la barre du haut après le rechargement
    st.rerun()


def _onglet_voir(ctx, entrepots, produits):
    with card("stk-voir", "Liste des stocks", "Recherchez par code, par produit ou par ville", icon_name="factory"):
        recherche = st.text_input("Rechercher", placeholder="Exemple : ENT-001, riz ou Lyon", key="gc_stk_recherche")
        resultats = crud.lire(ctx.db, recherche)
        if not resultats:
            empty_state("Aucun stock trouvé", "Essayez un autre mot.", icon_name="search")
            return
        # Une ligne de tableau par stock, avec des titres lisibles
        lignes = [{"Entrepôt": s["site_id"], "Ville": entrepots[s["site_id"]],
                   "Code produit": s["sku"], "Produit": produits[s["sku"]],
                   "Quantité": s["quantite"], "Seuil": s["seuil_reappro"],
                   "État": "À réapprovisionner" if s["quantite"] < s["seuil_reappro"] else "Suffisant"}
                  for s in resultats]
        st.dataframe(lignes, hide_index=True, width="stretch")


def _onglet_ajouter(ctx, stocks, entrepots, produits):
    # Le numéro change après chaque ajout réussi : Streamlit affiche alors des champs neufs.
    numero = st.session_state.get("gc_stk_numero", 0)
    with card("stk-ajouter", "Ajouter un stock", "Seuls les produits absents de l'entrepôt sont proposés",
              icon_name="factory"):
        # Pas de st.form ici : la liste des produits doit changer dès qu'on choisit un autre entrepôt.
        gauche, droite = st.columns(2, gap="medium")
        site_id = gauche.selectbox("Entrepôt", list(entrepots), key=f"gc_stk_site_{numero}",
                                   format_func=lambda code: f"{code} · {entrepots[code]}")
        deja = [s["sku"] for s in stocks if s["site_id"] == site_id]  # produits déjà dans cet entrepôt
        libres = [sku for sku in produits if sku not in deja]
        sku = droite.selectbox("Produit", libres, key=f"gc_stk_produit_{numero}_{site_id}",
                               format_func=lambda code: f"{code} · {produits[code]}")
        quantite = gauche.number_input("Quantité", min_value=0, max_value=1000000, value=100, key=f"gc_stk_qte_{numero}")
        seuil = droite.number_input("Seuil de réapprovisionnement", min_value=0, max_value=1000000, value=50,
                                    key=f"gc_stk_seuil_{numero}")
        # sku vaut None si l'entrepôt contient déjà tous les produits
        if st.button("Ajouter le stock", type="primary", icon=":material/add:", disabled=sku is None):
            try:
                stock_id = crud.creer(ctx.db, site_id, sku, quantite, seuil)
            except Exception as erreur:  # noqa: BLE001
                st.error(f"Ajout impossible. {erreur}")
                return
            st.session_state["gc_stk_numero"] = numero + 1
            _terminer(ctx, f"Stock {stock_id} ajouté")


def _onglet_modifier(ctx, stocks, noms):
    par_code = {s["stock_id"]: s for s in stocks}
    with card("stk-modifier", "Modifier un stock", "Seuls la quantité et le seuil peuvent changer", icon_name="factory"):
        if not stocks:
            empty_state("Aucun stock", "Ajoutez d'abord un stock.", icon_name="factory")
            return
        stock_id = st.selectbox("Stock à modifier", list(noms), format_func=noms.get, key="gc_stk_modif")
        stock = par_code[stock_id]
        # Le code est dans le nom du formulaire : changer de stock recharge les bonnes valeurs.
        with st.form(f"gc_stk_modif_{stock_id}"):
            gauche, droite = st.columns(2, gap="medium")
            quantite = gauche.number_input("Nouvelle quantité", min_value=0, max_value=1000000, value=stock["quantite"])
            seuil = droite.number_input("Nouveau seuil de réapprovisionnement", min_value=0, max_value=1000000,
                                        value=stock["seuil_reappro"])
            valide = st.form_submit_button("Enregistrer", type="primary", icon=":material/save:")
        if valide:
            try:
                crud.modifier(ctx.db, stock_id, quantite, seuil)
            except Exception as erreur:  # noqa: BLE001
                st.error(f"Modification impossible. {erreur}")
                return
            _terminer(ctx, f"Stock {stock_id} modifié")


def _onglet_supprimer(ctx, noms):
    with card("stk-supprimer", "Supprimer un stock", "Le produit est retiré de l'entrepôt, mais reste dans le catalogue",
              icon_name="alert", tone="danger"):
        if not noms:
            empty_state("Aucun stock", "Il n'y a rien à supprimer.", icon_name="factory")
            return
        stock_id = st.selectbox("Stock à supprimer", list(noms), format_func=noms.get, key="gc_stk_suppr")
        confirme = st.checkbox(f"Je confirme la suppression définitive de {stock_id}", key=f"gc_stk_ok_{stock_id}")
        # Le bouton reste désactivé (disabled) tant que la case n'est pas cochée.
        with st.container(key="gc-danger-stock"):
            clic = st.button("Supprimer le stock", icon=":material/delete:", disabled=not confirme)
        if clic:
            try:
                crud.supprimer(ctx.db, stock_id)
            except Exception as erreur:  # noqa: BLE001
                st.error(str(erreur))
                return
            _terminer(ctx, f"Stock {stock_id} supprimé")
