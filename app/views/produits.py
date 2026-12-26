"""Gestion des produits : voir, ajouter, modifier, supprimer."""
import streamlit as st

from app.components.badges import badge
from app.components.cards import card, empty_state, fmt, page_header
from mongo import crud_produits as crud
from neo4j_db.nettoyage import effacer_produits_supprimes
from neo4j_db.sync_mongo_to_neo4j import main as synchroniser


def render(ctx) -> None:
    # Fonction appelée par dashboard.py. ctx.db = connexion MongoDB, ctx.drv = connexion Neo4j.
    produits = crud.lire(ctx.db) if ctx.mongo_ok else []
    page_header("Gestion des données", "Gestion des produits",
                "Consultez, ajoutez, modifiez ou supprimez les produits du catalogue.",
                aside=badge(f"{fmt(len(produits))} produits", "neutral", square=True))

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
        _onglet_modifier(ctx, produits)
    with supprimer:
        _onglet_supprimer(ctx, produits)


def _terminer(ctx, message):
    """Après un changement dans MongoDB : met Neo4j à jour, puis recharge la page avec un message."""
    try:
        effacer_produits_supprimes(ctx.db, ctx.drv)
        synchroniser()
    except Exception:  # noqa: BLE001
        st.error(f"{message} dans MongoDB, mais Neo4j n'a pas pu être mis à jour. "
                 "Vérifiez Neo4j : il sera corrigé au prochain changement réussi.")
        return
    st.session_state["gc_flash"] = message  # affiché par la barre du haut après le rechargement
    st.rerun()


def _nom(produit):
    """Texte affiché dans les listes déroulantes, ex. « SKU-0001 · Riz Standard »."""
    return f"{produit['sku']} · {produit['libelle']}"


def _onglet_voir(ctx):
    with card("prod-voir", "Liste des produits", "Recherchez par code ou par libellé", icon_name="package"):
        recherche = st.text_input("Rechercher", placeholder="Exemple : riz ou SKU-0001", key="gc_prod_recherche")
        resultats = crud.lire(ctx.db, recherche)
        if not resultats:
            empty_state("Aucun produit trouvé", "Essayez un autre mot.", icon_name="search")
            return
        # column_config donne un titre lisible à chaque champ ; column_order choisit les colonnes et leur ordre
        st.dataframe(resultats, hide_index=True, width="stretch",
                     column_order=["sku", "libelle", "categorie", "prix_unitaire", "poids_kg", "fournisseurs"],
                     column_config={
                         "sku": "Code", "libelle": "Libellé", "categorie": "Catégorie",
                         "prix_unitaire": st.column_config.NumberColumn("Prix (€)", format="%.2f"),
                         "poids_kg": st.column_config.NumberColumn("Poids (kg)", format="%.2f"),
                         "fournisseurs": "Fournisseurs"})


def _onglet_ajouter(ctx):
    # noms = {"FOU-001": "nom du fournisseur", ...}
    noms = {f["fournisseur_id"]: f["raison_sociale"] for f in ctx.db.fournisseurs.find().sort("fournisseur_id", 1)}
    # Le numéro change après chaque ajout réussi : Streamlit affiche alors un formulaire vide.
    numero = st.session_state.get("gc_prod_numero", 0)
    with card("prod-ajouter", "Ajouter un produit", "Le code du produit est créé automatiquement", icon_name="package"):
        with st.form(f"gc_prod_ajout_{numero}"):
            gauche, droite = st.columns(2, gap="medium")
            libelle = gauche.text_input("Libellé")
            categorie = droite.selectbox("Catégorie", ctx.db.produits.distinct("categorie"))
            prix = gauche.number_input("Prix unitaire (€)", min_value=0.01, value=10.0)
            poids = droite.number_input("Poids (kg)", min_value=0.01, value=1.0)
            empreinte = gauche.number_input("Empreinte carbone (kg CO₂e par unité)", min_value=0.0, value=1.0)
            fournisseurs = droite.multiselect("Fournisseurs", list(noms), placeholder="Choisissez au moins un fournisseur",
                                              format_func=lambda code: f"{code} · {noms[code]}")
            valide = st.form_submit_button("Ajouter le produit", type="primary", icon=":material/add:")
        if valide:
            try:
                sku = crud.creer(ctx.db, libelle, categorie, poids, prix, empreinte, fournisseurs)
            except Exception as erreur:  # noqa: BLE001
                st.error(f"Ajout impossible. {erreur}")
                return
            st.session_state["gc_prod_numero"] = numero + 1
            _terminer(ctx, f"Produit {sku} ajouté")


def _onglet_modifier(ctx, produits):
    with card("prod-modifier", "Modifier un produit", "Seuls le libellé et le prix peuvent changer", icon_name="package"):
        if not produits:
            empty_state("Aucun produit", "Ajoutez d'abord un produit.", icon_name="package")
            return
        produit = st.selectbox("Produit à modifier", produits, format_func=_nom, key="gc_prod_modif")
        sku = produit["sku"]
        # Le code est dans le nom du formulaire : changer de produit recharge les bonnes valeurs.
        with st.form(f"gc_prod_modif_{sku}"):
            gauche, droite = st.columns(2, gap="medium")
            libelle = gauche.text_input("Nouveau libellé", value=produit["libelle"])
            prix = droite.number_input("Nouveau prix unitaire (€)", min_value=0.01, value=produit["prix_unitaire"])
            valide = st.form_submit_button("Enregistrer", type="primary", icon=":material/save:")
        if valide:
            try:
                crud.modifier(ctx.db, sku, libelle, prix)
            except Exception as erreur:  # noqa: BLE001
                st.error(f"Modification impossible. {erreur}")
                return
            _terminer(ctx, f"Produit {sku} modifié")


def _onglet_supprimer(ctx, produits):
    with card("prod-supprimer", "Supprimer un produit",
              "Impossible si le produit est utilisé dans une commande ou un stock", icon_name="alert", tone="danger"):
        if not produits:
            empty_state("Aucun produit", "Il n'y a rien à supprimer.", icon_name="package")
            return
        produit = st.selectbox("Produit à supprimer", produits, format_func=_nom, key="gc_prod_suppr")
        sku = produit["sku"]
        confirme = st.checkbox(f"Je confirme la suppression définitive de {_nom(produit)}", key=f"gc_prod_ok_{sku}")
        # Le bouton reste désactivé (disabled) tant que la case n'est pas cochée.
        with st.container(key="gc-danger-produit"):
            clic = st.button("Supprimer le produit", icon=":material/delete:", disabled=not confirme)
        if clic:
            try:
                crud.supprimer(ctx.db, sku)
            except Exception as erreur:  # noqa: BLE001
                st.error(str(erreur))
                return
            _terminer(ctx, f"Produit {sku} supprimé")
