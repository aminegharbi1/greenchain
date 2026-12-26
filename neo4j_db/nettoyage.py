"""Nettoyage de Neo4j : efface ce qui n'existe plus dans MongoDB.

La synchronisation utilise MERGE : elle ajoute et met à jour, mais n'efface jamais rien.
Ces fonctions font donc la partie manquante.
"""


def effacer_produits_supprimes(db, driver):
    """Efface de Neo4j les produits absents de MongoDB."""
    skus = db.produits.distinct("sku")  # tous les codes encore présents dans MongoDB
    with driver.session() as session:
        # DETACH DELETE : efface le nœud ET ses relations (FOURNIT, APPARTIENT_A...)
        session.run("MATCH (p:Produit) WHERE NOT p.sku IN $skus DETACH DELETE p", skus=skus).consume()


def effacer_relations_commandes(driver):
    """Efface toutes les relations A_COMMANDE. La synchronisation les recrée ensuite avec les bons totaux."""
    with driver.session() as session:
        session.run("MATCH (:Client)-[a:A_COMMANDE]->(:Produit) DELETE a").consume()


def effacer_stocks_supprimes(db, driver):
    """Efface de Neo4j les relations STOCKE dont le stock n'existe plus dans MongoDB."""
    codes = db.stocks.distinct("stock_id")  # ex. "STK-ENT-001-SKU-0096"
    with driver.session() as session:
        # On reconstruit le code du stock à partir de l'entrepôt et du produit, puis on le cherche dans la liste.
        session.run("""MATCH (e:Entrepot)-[s:STOCKE]->(p:Produit)
                       WHERE NOT 'STK-' + e.site_id + '-' + p.sku IN $codes DELETE s""", codes=codes).consume()
