"""CRUD de la collection commandes : creer, lire, modifier, supprimer.

Ces fonctions parlent seulement à MongoDB. Si une règle n'est pas respectée,
elles lèvent une ValueError avec un message en français, que la page affiche.
"""
import re
from datetime import datetime

# Les statuts dans l'ordre : une commande avance dans cette liste, elle ne recule jamais.
STATUTS = ["CREEE", "PREPAREE", "EXPEDIEE", "LIVREE", "ANNULEE"]
# Une commande qui a l'un de ces statuts ne peut plus changer.
STATUTS_FINAUX = ["LIVREE", "ANNULEE"]

# Estimation du CO₂ : mêmes valeurs que dans data/generate_data.py
DISTANCE_KM = 375                                             # distance moyenne supposée
FACTEURS_CO2 = {"ROUTE": 0.090, "RAIL": 0.020, "FLUVIAL": 0.030}  # kg de CO₂ par tonne et par km


def calculer(produit, quantite, mode):
    """Renvoie le total (€), le poids (kg) et le CO₂ estimé (kg) d'une commande."""
    total = quantite * produit["prix_unitaire"]
    poids = quantite * produit["poids_kg"]
    co2 = poids / 1000 * DISTANCE_KM * FACTEURS_CO2[mode]  # poids / 1000 : des kg aux tonnes
    return round(total, 2), round(poids, 2), round(co2, 2)


def creer(db, client_id, sku, quantite, mode):
    """Ajoute une commande d'un seul produit et renvoie son code."""
    produit = db.produits.find_one({"sku": sku})
    if produit is None or db.clients.find_one({"client_id": client_id}) is None:
        raise ValueError("Le client ou le produit n'existe plus.")
    total, poids, co2 = calculer(produit, quantite, mode)
    # On cherche le plus grand code existant, puis on ajoute 1 : CMD-01200 -> CMD-01201
    derniere = db.commandes.find_one(sort=[("commande_id", -1)])
    numero = int(derniere["commande_id"][4:]) + 1 if derniere else 1
    commande_id = f"CMD-{numero:05d}"
    # Le libellé et le prix sont copiés : la commande ne change pas si le produit change plus tard.
    ligne = {"sku": sku, "libelle": produit["libelle"], "quantite": int(quantite),
             "prix_unitaire": produit["prix_unitaire"], "montant": float(total)}
    db.commandes.insert_one({
        "commande_id": commande_id, "client_id": client_id, "date_commande": datetime.now(),
        "statut": "CREEE", "lignes": [ligne], "montant_total": float(total), "poids_total_kg": float(poids),
        "transport": {"mode_principal": mode, "co2_estime_kg": float(co2)}, "priorite": "standard",
    })
    return commande_id


def lire(db, recherche=""):
    """Renvoie les commandes (la plus récente d'abord) dont le code, le client ou un produit contient le texte."""
    motif = {"$regex": re.escape(recherche.strip()), "$options": "i"}
    filtre = {"$or": [{"commande_id": motif}, {"client_id": motif}, {"lignes.libelle": motif}]}
    return list(db.commandes.find(filtre, {"_id": 0}).sort("commande_id", -1))


def statuts_suivants(statut):
    """Renvoie les statuts possibles après celui-ci, ex. « EXPEDIEE » -> ["LIVREE", "ANNULEE"]."""
    if statut in STATUTS_FINAUX:
        return []
    return STATUTS[STATUTS.index(statut) + 1:]  # tout ce qui vient après dans la liste


def modifier(db, commande_id, statut, a_l_heure=False):
    """Modifie seulement le statut. Si la commande est livrée, on ajoute aussi les infos de livraison."""
    commande = db.commandes.find_one({"commande_id": commande_id})
    if commande is None:
        raise ValueError(f"La commande {commande_id} n'existe plus.")
    if statut not in statuts_suivants(commande["statut"]):
        raise ValueError(f"La commande {commande_id} ne peut pas passer de {commande['statut']} à {statut}.")
    champs = {"statut": statut}
    if statut == "LIVREE":
        champs["livraison"] = {"date": datetime.now(), "a_l_heure": a_l_heure}
    db.commandes.update_one({"commande_id": commande_id}, {"$set": champs})


def supprimer(db, commande_id):
    """Supprime une commande."""
    resultat = db.commandes.delete_one({"commande_id": commande_id})
    if resultat.deleted_count == 0:
        raise ValueError(f"La commande {commande_id} n'existe plus.")
