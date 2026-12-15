"""
Import des fichiers JSON dans MongoDB avec validation $jsonSchema et index uniques.
Script rejouable : les collections sont recréées à chaque exécution.
Usage : python mongo/load_mongo.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path

from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_DIR, MONGO_DB, MONGO_URI  # noqa: E402
from mongo.schemas import INDEXES, SCHEMAS  # noqa: E402

INT_FIELDS = {"capacite_palettes", "score_rse", "quantite", "seuil_reappro", "delai_preparation_h"}
FLOAT_FIELDS = {"lat", "lon", "poids_kg", "prix_unitaire", "distance_km", "duree_h", "cout_eur", "co2_kg",
                "montant", "montant_total", "poids_total_kg", "empreinte_kgco2e_unite", "co2_estime_kg"}


def typer(obj):
    """Convertit les types JSON en types BSON attendus par les validateurs (int/double/date)."""
    if isinstance(obj, list):
        return [typer(x) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in FLOAT_FIELDS and isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = float(v)
            elif k in INT_FIELDS and isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = int(v)
            elif k in ("date_commande", "date") and isinstance(v, str):
                out[k] = datetime.fromisoformat(v)
            else:
                out[k] = typer(v)
        return out
    return obj


def main():
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client[MONGO_DB]
    for name, schema in SCHEMAS.items():
        db.drop_collection(name)
        db.create_collection(name, validator={"$jsonSchema": schema}, validationLevel="strict",
                             validationAction="error")
        docs = [typer(d) for d in json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))]
        if name == "sites":  # point GeoJSON pour l'index 2dsphere
            for d in docs:
                d["coord_geo"] = {"type": "Point", "coordinates": [d["coord"]["lon"], d["coord"]["lat"]]}
        res = db[name].insert_many(docs)
        print(f"{name:12s} {len(res.inserted_ids):5d} documents insérés (validés par $jsonSchema)")
    for coll, keys, opts in INDEXES:
        db[coll].create_index(keys, **opts)
    print(f"{len(INDEXES)} index créés dont {sum(1 for i in INDEXES if i[2].get('unique'))} uniques")
    # Contrôle : un document invalide doit être rejeté
    try:
        db.routes.insert_one({"route_id": "RTE-99999", "mode": "TELEPORTATION"})
        print("ERREUR : document invalide accepté")
    except Exception as e:  # noqa: BLE001
        print(f"Contrôle validation OK : document invalide rejeté ({type(e).__name__})")


if __name__ == "__main__":
    main()
