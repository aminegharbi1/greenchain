"""Validateurs $jsonSchema et index des 7 collections MongoDB de GreenChain."""

COORD = {"bsonType": "object", "required": ["lat", "lon"],
         "properties": {"lat": {"bsonType": "double", "minimum": -90, "maximum": 90},
                        "lon": {"bsonType": "double", "minimum": -180, "maximum": 180}}}

SCHEMAS = {
    "sites": {
        "bsonType": "object",
        "required": ["site_id", "type", "nom", "ville", "pays", "coord", "capacite_palettes"],
        "properties": {
            "site_id": {"bsonType": "string", "pattern": "^(ENT|PLT|PORT)-[0-9]{3}$"},
            "type": {"enum": ["ENTREPOT", "PLATEFORME", "PORT"]},
            "nom": {"bsonType": "string", "minLength": 3},
            "ville": {"bsonType": "string"}, "region": {"bsonType": "string"},
            "pays": {"bsonType": "string", "minLength": 2, "maxLength": 2},
            "coord": COORD,
            "capacite_palettes": {"bsonType": "int", "minimum": 0},
            "equipements": {"bsonType": "array", "items": {"bsonType": "string"}},
        },
    },
    "fournisseurs": {
        "bsonType": "object",
        "required": ["fournisseur_id", "raison_sociale", "categorie", "pays", "coord", "score_rse"],
        "properties": {
            "fournisseur_id": {"bsonType": "string", "pattern": "^FOU-[0-9]{3}$"},
            "raison_sociale": {"bsonType": "string"},
            "categorie": {"bsonType": "string"},
            "coord": COORD,
            "certifications": {"bsonType": "array", "items": {"bsonType": "string"}},
            "score_rse": {"bsonType": "int", "minimum": 0, "maximum": 100},
            "bilan_carbone": {"bsonType": "object"},
        },
    },
    "clients": {
        "bsonType": "object",
        "required": ["client_id", "nom", "segment", "ville", "coord"],
        "properties": {
            "client_id": {"bsonType": "string", "pattern": "^CLI-[0-9]{3}$"},
            "segment": {"enum": ["Grande distribution", "Commerce de proximité", "E-commerce", "Industrie", "Restauration"]},
            "coord": COORD,
            "adresse": {"bsonType": "object", "required": ["rue", "cp", "ville"]},
        },
    },
    "produits": {
        "bsonType": "object",
        "required": ["sku", "libelle", "categorie", "poids_kg", "prix_unitaire", "fournisseurs"],
        "properties": {
            "sku": {"bsonType": "string", "pattern": "^SKU-[0-9]{4}$"},
            "poids_kg": {"bsonType": "double", "minimum": 0},
            "prix_unitaire": {"bsonType": "double", "minimum": 0},
            "fournisseurs": {"bsonType": "array", "minItems": 1, "items": {"bsonType": "string"}},
        },
    },
    "routes": {
        "bsonType": "object",
        "required": ["route_id", "origine", "destination", "mode", "distance_km", "duree_h", "cout_eur", "co2_kg", "actif"],
        "properties": {
            "route_id": {"bsonType": "string", "pattern": "^RTE-[0-9]{5}$"},
            "mode": {"enum": ["ROUTE", "RAIL", "FLUVIAL", "MARITIME"]},
            "distance_km": {"bsonType": "double", "minimum": 0},
            "duree_h": {"bsonType": "double", "minimum": 0},
            "cout_eur": {"bsonType": "double", "minimum": 0},
            "co2_kg": {"bsonType": "double", "minimum": 0},
            "actif": {"bsonType": "bool"},
        },
    },
    "stocks": {
        "bsonType": "object",
        "required": ["stock_id", "site_id", "sku", "quantite", "seuil_reappro"],
        "properties": {
            "quantite": {"bsonType": "int", "minimum": 0},
            "seuil_reappro": {"bsonType": "int", "minimum": 0},
            "lots": {"bsonType": "array"},
        },
    },
    "commandes": {
        "bsonType": "object",
        "required": ["commande_id", "client_id", "date_commande", "statut", "lignes", "montant_total"],
        "properties": {
            "commande_id": {"bsonType": "string", "pattern": "^CMD-[0-9]{5}$"},
            "date_commande": {"bsonType": "date"},
            "statut": {"enum": ["CREEE", "PREPAREE", "EXPEDIEE", "LIVREE", "ANNULEE"]},
            "lignes": {"bsonType": "array", "minItems": 1,
                       "items": {"bsonType": "object", "required": ["sku", "quantite", "prix_unitaire"],
                                 "properties": {"quantite": {"bsonType": "int", "minimum": 1}}}},
            "montant_total": {"bsonType": "double", "minimum": 0},
        },
    },
}

# (collection, clés, options)
INDEXES = [
    ("sites", [("site_id", 1)], {"unique": True, "name": "uk_site_id"}),
    ("sites", [("type", 1), ("region", 1)], {"name": "ix_type_region"}),
    ("sites", [("coord_geo", "2dsphere")], {"name": "ix_geo"}),
    ("fournisseurs", [("fournisseur_id", 1)], {"unique": True, "name": "uk_fournisseur_id"}),
    ("fournisseurs", [("categorie", 1), ("score_rse", -1)], {"name": "ix_cat_rse"}),
    ("clients", [("client_id", 1)], {"unique": True, "name": "uk_client_id"}),
    ("clients", [("region", 1), ("segment", 1)], {"name": "ix_region_segment"}),
    ("produits", [("sku", 1)], {"unique": True, "name": "uk_sku"}),
    ("routes", [("route_id", 1)], {"unique": True, "name": "uk_route_id"}),
    ("routes", [("origine", 1), ("destination", 1), ("mode", 1)], {"unique": True, "name": "uk_troncon"}),
    ("routes", [("mode", 1), ("co2_kg", 1)], {"name": "ix_mode_co2"}),
    ("stocks", [("stock_id", 1)], {"unique": True, "name": "uk_stock_id"}),
    ("stocks", [("site_id", 1), ("sku", 1)], {"unique": True, "name": "uk_site_sku"}),
    ("commandes", [("commande_id", 1)], {"unique": True, "name": "uk_commande_id"}),
    # index composé "ESR" (Égalité, Tri, Intervalle) utilisé pour la mesure explain avant/après
    ("commandes", [("client_id", 1), ("statut", 1), ("date_commande", -1)], {"name": "ix_client_statut_date"}),
    ("commandes", [("lignes.sku", 1)], {"name": "ix_lignes_sku"}),
]
