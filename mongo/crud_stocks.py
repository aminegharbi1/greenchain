"""CRUD de la collection stocks : creer, lire, modifier, supprimer.

Ces fonctions parlent seulement à MongoDB. Si une règle n'est pas respectée,
elles lèvent une ValueError avec un message en français, que la page affiche.
"""
import re
from datetime import datetime


def creer(db, site_id, sku, quantite, seuil):
    """Ajoute un produit dans un entrepôt et renvoie le code du stock."""
    if db.sites.find_one({"site_id": site_id, "type": "ENTREPOT"}) is None:
        raise ValueError("Cet entrepôt n'existe plus.")
    if db.produits.find_one({"sku": sku}) is None:
        raise ValueError("Ce produit n'existe plus.")
    if db.stocks.find_one({"site_id": site_id, "sku": sku}):
        raise ValueError(f"Le produit {sku} est déjà dans l'entrepôt {site_id}.")
    stock_id = f"STK-{site_id}-{sku}"  # même format que les stocks existants
    # int(...) : le schéma de validation exige des nombres entiers
    db.stocks.insert_one({
        "stock_id": stock_id, "site_id": site_id, "sku": sku,
        "quantite": int(quantite), "seuil_reappro": int(seuil),
        "maj": datetime.now().isoformat(timespec="seconds"),  # date de mise à jour, en texte comme les autres
    })
    return stock_id


def lire(db, recherche=""):
    """Renvoie les stocks dont le code, le nom du produit ou la ville contient le texte recherché."""
    motif = {"$regex": re.escape(recherche.strip()), "$options": "i"}
    # Le stock contient seulement des codes : on cherche d'abord les produits et les sites qui correspondent.
    skus = db.produits.distinct("sku", {"libelle": motif})
    sites = db.sites.distinct("site_id", {"ville": motif})
    filtre = {"$or": [{"stock_id": motif}, {"sku": {"$in": skus}}, {"site_id": {"$in": sites}}]}
    return list(db.stocks.find(filtre, {"_id": 0}).sort("stock_id", 1))


def modifier(db, stock_id, quantite, seuil):
    """Modifie seulement la quantité et le seuil (la date de mise à jour suit automatiquement)."""
    resultat = db.stocks.update_one({"stock_id": stock_id}, {"$set": {
        "quantite": int(quantite), "seuil_reappro": int(seuil),
        "maj": datetime.now().isoformat(timespec="seconds")}})
    if resultat.matched_count == 0:
        raise ValueError(f"Le stock {stock_id} n'existe plus.")


def supprimer(db, stock_id):
    """Supprime une ligne de stock."""
    resultat = db.stocks.delete_one({"stock_id": stock_id})
    if resultat.deleted_count == 0:
        raise ValueError(f"Le stock {stock_id} n'existe plus.")
