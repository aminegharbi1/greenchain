"""CRUD de la collection produits : creer, lire, modifier, supprimer.

Ces fonctions parlent seulement à MongoDB. Si une règle n'est pas respectée,
elles lèvent une ValueError avec un message en français, que la page affiche.
"""
import re


def creer(db, libelle, categorie, poids_kg, prix, empreinte, fournisseurs):
    """Ajoute un produit et renvoie son code (sku)."""
    if not libelle.strip():
        raise ValueError("Le libellé est obligatoire.")
    if not fournisseurs:
        raise ValueError("Choisissez au moins un fournisseur.")
    # On cherche le plus grand code existant, puis on ajoute 1 : SKU-0100 -> SKU-0101
    dernier = db.produits.find_one(sort=[("sku", -1)])
    numero = int(dernier["sku"][4:]) + 1 if dernier else 1
    sku = f"SKU-{numero:04d}"
    # float(...) : le schéma de validation exige des nombres décimaux (type « double »)
    db.produits.insert_one({
        "sku": sku, "libelle": libelle.strip(), "categorie": categorie,
        "poids_kg": float(poids_kg), "prix_unitaire": float(prix),
        "fournisseurs": fournisseurs, "empreinte_kgco2e_unite": float(empreinte),
    })
    return sku


def lire(db, recherche=""):
    """Renvoie les produits dont le code ou le libellé contient le texte recherché."""
    # re.escape : les caractères spéciaux tapés par l'utilisateur sont lus comme du texte normal
    # "$options": "i" : on ne fait pas de différence entre majuscules et minuscules
    motif = {"$regex": re.escape(recherche.strip()), "$options": "i"}
    filtre = {"$or": [{"sku": motif}, {"libelle": motif}]}
    return list(db.produits.find(filtre, {"_id": 0}).sort("sku", 1))


def modifier(db, sku, libelle, prix):
    """Modifie seulement le libellé et le prix d'un produit."""
    if not libelle.strip():
        raise ValueError("Le libellé est obligatoire.")
    resultat = db.produits.update_one(
        {"sku": sku}, {"$set": {"libelle": libelle.strip(), "prix_unitaire": float(prix)}})
    if resultat.matched_count == 0:
        raise ValueError(f"Le produit {sku} n'existe plus.")


def supprimer(db, sku):
    """Supprime un produit, sauf s'il est utilisé dans une commande ou un stock."""
    nb_commandes = db.commandes.count_documents({"lignes.sku": sku})
    nb_stocks = db.stocks.count_documents({"sku": sku})
    if nb_commandes or nb_stocks:
        raise ValueError(f"Suppression refusée : {sku} est utilisé dans {nb_commandes} commande(s) "
                         f"et {nb_stocks} stock(s).")
    resultat = db.produits.delete_one({"sku": sku})
    if resultat.deleted_count == 0:
        raise ValueError(f"Le produit {sku} n'existe plus.")
