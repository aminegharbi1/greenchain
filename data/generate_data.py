"""
Génération du jeu de données SYNTHÉTIQUE de GreenChain.

Toutes les entreprises, commandes et quantités sont fictives. Les villes et leurs
coordonnées GPS sont réelles (approximatives) afin d'obtenir des distances
plausibles. Les facteurs d'émission sont des HYPOTHÈSES d'ordre de grandeur
inspirées des valeurs publiques de la Base Empreinte ADEME (kg CO2e / t.km).

Sortie : data/json/<collection>.json (un tableau JSON par collection MongoDB).
Usage  : python data/generate_data.py
"""
import json
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_DIR, SEED  # noqa: E402

rng = random.Random(SEED)

# --------------------------------------------------------------------------
# Référentiel géographique (villes réelles, coordonnées approximatives)
# --------------------------------------------------------------------------
VILLES = [
    # nom, region, pays, lat, lon, gare_fret, voie_fluviale
    ("Paris", "Île-de-France", "FR", 48.857, 2.352, True, True),
    ("Lyon", "Auvergne-Rhône-Alpes", "FR", 45.764, 4.836, True, True),
    ("Marseille", "Provence-Alpes-Côte d'Azur", "FR", 43.296, 5.370, True, False),
    ("Lille", "Hauts-de-France", "FR", 50.629, 3.057, True, True),
    ("Toulouse", "Occitanie", "FR", 43.604, 1.444, True, False),
    ("Bordeaux", "Nouvelle-Aquitaine", "FR", 44.838, -0.579, True, True),
    ("Nantes", "Pays de la Loire", "FR", 47.218, -1.554, True, True),
    ("Strasbourg", "Grand Est", "FR", 48.573, 7.752, True, True),
    ("Rennes", "Bretagne", "FR", 48.117, -1.678, True, False),
    ("Le Havre", "Normandie", "FR", 49.494, 0.108, True, True),
    ("Rouen", "Normandie", "FR", 49.443, 1.099, True, True),
    ("Dunkerque", "Hauts-de-France", "FR", 51.034, 2.377, True, True),
    ("Metz", "Grand Est", "FR", 49.119, 6.176, True, True),
    ("Nancy", "Grand Est", "FR", 48.692, 6.184, True, True),
    ("Dijon", "Bourgogne-Franche-Comté", "FR", 47.322, 5.041, True, False),
    ("Clermont-Ferrand", "Auvergne-Rhône-Alpes", "FR", 45.778, 3.087, True, False),
    ("Montpellier", "Occitanie", "FR", 43.611, 3.877, True, False),
    ("Nice", "Provence-Alpes-Côte d'Azur", "FR", 43.710, 7.262, False, False),
    ("Grenoble", "Auvergne-Rhône-Alpes", "FR", 45.188, 5.724, True, False),
    ("Tours", "Centre-Val de Loire", "FR", 47.394, 0.685, True, False),
    ("Orléans", "Centre-Val de Loire", "FR", 47.903, 1.909, True, False),
    ("Reims", "Grand Est", "FR", 49.258, 4.032, True, False),
    ("Amiens", "Hauts-de-France", "FR", 49.894, 2.296, True, False),
    ("Caen", "Normandie", "FR", 49.183, -0.371, True, False),
    ("Brest", "Bretagne", "FR", 48.390, -4.486, False, False),
    ("Limoges", "Nouvelle-Aquitaine", "FR", 45.834, 1.261, True, False),
    ("Poitiers", "Nouvelle-Aquitaine", "FR", 46.580, 0.340, True, False),
    ("Perpignan", "Occitanie", "FR", 42.699, 2.895, True, False),
    ("Avignon", "Provence-Alpes-Côte d'Azur", "FR", 43.949, 4.806, True, True),
    ("Saint-Étienne", "Auvergne-Rhône-Alpes", "FR", 45.440, 4.387, True, False),
    ("Le Mans", "Pays de la Loire", "FR", 48.006, 0.199, True, False),
    ("Mulhouse", "Grand Est", "FR", 47.750, 7.336, True, True),
    ("Valence", "Auvergne-Rhône-Alpes", "FR", 44.933, 4.892, True, True),
    ("Fos-sur-Mer", "Provence-Alpes-Côte d'Azur", "FR", 43.438, 4.945, True, True),
    ("Barcelone", "Catalogne", "ES", 41.385, 2.173, True, False),
    ("Madrid", "Madrid", "ES", 40.417, -3.704, True, False),
    ("Milan", "Lombardie", "IT", 45.464, 9.190, True, False),
    ("Turin", "Piémont", "IT", 45.070, 7.687, True, False),
    ("Francfort", "Hesse", "DE", 50.110, 8.682, True, True),
    ("Anvers", "Flandre", "BE", 51.219, 4.402, True, True),
    ("Bruxelles", "Bruxelles-Capitale", "BE", 50.850, 4.352, True, True),
    ("Genève", "Genève", "CH", 46.204, 6.143, True, False),
]
VILLE_IDX = {v[0]: v for v in VILLES}
PORTS = ["Le Havre", "Marseille", "Dunkerque", "Fos-sur-Mer", "Anvers", "Nantes", "Bordeaux"]

# --------------------------------------------------------------------------
# Hypothèses de modélisation des transports (documentées dans le cahier des charges)
# --------------------------------------------------------------------------
CHARGE_T = 10  # tonnage moyen d'un envoi (hypothèse)
MODES = {
    #            €/t.km  km/h moy  kgCO2e/t.km  facteur détour  temps fixe (h)
    "ROUTE":    {"cout": 0.085, "vitesse": 65, "co2": 0.090, "detour": 1.25, "fixe": 1.0},
    "RAIL":     {"cout": 0.050, "vitesse": 45, "co2": 0.020, "detour": 1.30, "fixe": 6.0},
    "FLUVIAL":  {"cout": 0.035, "vitesse": 12, "co2": 0.030, "detour": 1.45, "fixe": 8.0},
    "MARITIME": {"cout": 0.020, "vitesse": 28, "co2": 0.012, "detour": 1.60, "fixe": 12.0},
}

CATEGORIES = {
    "Alimentaire sec": ["Riz", "Pâtes", "Farine", "Sucre", "Café", "Huile d'olive"],
    "Frais": ["Yaourts", "Fromage", "Légumes bio", "Fruits de saison"],
    "Hygiène": ["Savon", "Shampoing", "Dentifrice", "Lessive écologique"],
    "Électronique": ["Batterie lithium", "Câble USB-C", "Écran 24 pouces", "Routeur Wi-Fi"],
    "Textile": ["T-shirt coton bio", "Jean recyclé", "Veste technique"],
    "Bricolage": ["Perceuse", "Peinture acrylique", "Vis inox", "Panneau bois"],
}
CERTIFS = ["ISO 14001", "ISO 9001", "ISO 50001", "EcoVadis Gold", "EcoVadis Silver", "FSC", "Fairtrade", "SA8000"]
SEGMENTS = ["Grande distribution", "Commerce de proximité", "E-commerce", "Industrie", "Restauration"]
STATUTS = ["CREEE", "PREPAREE", "EXPEDIEE", "LIVREE", "LIVREE", "LIVREE", "ANNULEE"]
PREFIXES = ["Nova", "Verde", "Alpha", "Terra", "Bio", "Eco", "Atlas", "Lumen", "Orion", "Sol", "Arbor", "Kappa"]
SUFFIXES = ["Industries", "Distribution", "Agro", "Logistique", "Tech", "Textiles", "Foods", "Supply", "Trading"]


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(d))


def jitter(lat, lon, km=15):
    return round(lat + rng.uniform(-km, km) / 111, 4), round(lon + rng.uniform(-km, km) / 78, 4)


def nom_societe():
    return f"{rng.choice(PREFIXES)}{rng.choice(PREFIXES).lower()} {rng.choice(SUFFIXES)}"


def build_sites():
    sites, fournisseurs, clients = [], [], []
    villes_fr = [v for v in VILLES if v[2] == "FR"]
    # Ports
    for i, p in enumerate(PORTS, 1):
        v = VILLE_IDX[p]
        sites.append({"site_id": f"PORT-{i:03d}", "type": "PORT", "nom": f"Terminal portuaire de {p}",
                      "ville": p, "region": v[1], "pays": v[2], "coord": {"lat": v[3], "lon": v[4]},
                      "capacite_palettes": rng.randint(40000, 120000),
                      "equipements": ["portique", "terminal conteneurs"] + (["terminal ferroviaire"] if v[5] else []),
                      "acces": {"rail": v[5], "fluvial": v[6], "maritime": True}})
    # Entrepôts (40)
    for i in range(1, 41):
        v = villes_fr[(i - 1) % len(villes_fr)] if i <= len(villes_fr) else rng.choice(VILLES)
        lat, lon = jitter(v[3], v[4])
        eq = rng.sample(["quais frigorifiques", "zone ADR", "panneaux solaires", "robotisation", "mezzanine",
                         "chambre froide négative", "recharge camions électriques"], k=rng.randint(1, 4))
        doc = {"site_id": f"ENT-{i:03d}", "type": "ENTREPOT", "nom": f"Entrepôt {v[0]} {i}", "ville": v[0],
               "region": v[1], "pays": v[2], "coord": {"lat": lat, "lon": lon},
               "capacite_palettes": rng.randint(5000, 45000), "equipements": eq,
               "acces": {"rail": v[5], "fluvial": v[6], "maritime": False}}
        if "panneaux solaires" in eq:
            doc["energie"] = {"photovoltaique_kwc": rng.randint(200, 2500), "part_renouvelable": rng.randint(30, 100)}
        if rng.random() < 0.3:
            doc["certification_site"] = rng.choice(["HQE", "BREEAM Very Good", "LEED Gold"])
        sites.append(doc)
    # Plateformes de cross-dock / distribution (40)
    for i in range(1, 41):
        v = rng.choice(villes_fr)
        lat, lon = jitter(v[3], v[4], 25)
        sites.append({"site_id": f"PLT-{i:03d}", "type": "PLATEFORME", "nom": f"Plateforme {v[0]} {i}",
                      "ville": v[0], "region": v[1], "pays": v[2], "coord": {"lat": lat, "lon": lon},
                      "capacite_palettes": rng.randint(800, 8000),
                      "equipements": rng.sample(["cross-dock", "tri automatique", "consigne urbaine", "vélos-cargos",
                                                 "flotte GNV", "flotte électrique"], k=rng.randint(1, 3)),
                      "horaires": {"ouverture": "05:00", "fermeture": rng.choice(["20:00", "22:00", "23:30"])},
                      "acces": {"rail": v[5] and rng.random() < 0.5, "fluvial": False, "maritime": False}})
    # Fournisseurs (70) — attributs RSE variables
    for i in range(1, 71):
        v = rng.choice(VILLES)
        lat, lon = jitter(v[3], v[4], 30)
        cat = rng.choice(list(CATEGORIES))
        doc = {"fournisseur_id": f"FOU-{i:03d}", "raison_sociale": nom_societe(), "categorie": cat,
               "ville": v[0], "region": v[1], "pays": v[2], "coord": {"lat": lat, "lon": lon},
               "certifications": rng.sample(CERTIFS, k=rng.randint(0, 3)),
               "score_rse": rng.randint(35, 95), "delai_preparation_h": rng.choice([12, 24, 24, 48, 72]),
               "contact": {"email": f"contact{i}@fournisseur-fictif.example", "tel": f"+33 1 00 00 {i:02d} 00"},
               "acces": {"rail": v[5] and rng.random() < 0.6, "fluvial": False, "maritime": False}}
        if rng.random() < 0.4:
            doc["bilan_carbone"] = {"annee": rng.choice([2023, 2024, 2025]),
                                    "scope1_t": rng.randint(100, 5000), "scope2_t": rng.randint(50, 2000),
                                    "scope3_t": rng.randint(1000, 60000)}
        if rng.random() < 0.25:
            doc["engagement_sbti"] = True
        fournisseurs.append(doc)
    # Clients (200)
    for i in range(1, 201):
        v = rng.choice(villes_fr)
        lat, lon = jitter(v[3], v[4], 20)
        seg = rng.choice(SEGMENTS)
        doc = {"client_id": f"CLI-{i:03d}", "nom": f"{nom_societe()} ({seg})", "segment": seg,
               "ville": v[0], "region": v[1], "pays": v[2], "coord": {"lat": lat, "lon": lon},
               "adresse": {"rue": f"{rng.randint(1, 200)} rue de la Logistique", "cp": f"{rng.randint(1, 95):02d}{rng.randint(0, 999):03d}",
                           "ville": v[0]},
               "preferences": {"livraison_bas_carbone": rng.random() < 0.45,
                               "creneau": rng.choice(["matin", "après-midi", "nuit", "indifférent"])}}
        if seg == "E-commerce":
            doc["volume_colis_mois"] = rng.randint(500, 20000)
        if seg == "Restauration":
            doc["exigence_froid"] = True
        clients.append(doc)
    return sites, fournisseurs, clients


def build_produits(fournisseurs):
    produits, n = [], 0
    for cat, noms in CATEGORIES.items():
        fours_cat = [f for f in fournisseurs if f["categorie"] == cat] or fournisseurs
        for nom in noms:
            for gamme in ["Standard", "Premium", "Éco", "Pro"][: rng.randint(2, 4)]:
                n += 1
                if n > 100:
                    break
                doc = {"sku": f"SKU-{n:04d}", "libelle": f"{nom} {gamme}", "categorie": cat,
                       "poids_kg": round(rng.uniform(0.2, 25), 2), "prix_unitaire": round(rng.uniform(1.5, 450), 2),
                       "fournisseurs": [f["fournisseur_id"] for f in rng.sample(fours_cat, k=min(len(fours_cat), rng.randint(1, 3)))],
                       "empreinte_kgco2e_unite": round(rng.uniform(0.05, 30), 2)}
                if cat == "Frais":
                    doc["temperature"] = {"min_c": 2, "max_c": 6}
                if cat == "Électronique":
                    doc["garantie_mois"] = rng.choice([12, 24, 36])
                if nom == "Batterie lithium":
                    doc["matiere_dangereuse"] = {"classe_adr": "9", "onu": "UN3480"}
                produits.append(doc)
    # compléter à 100
    while len(produits) < 100:
        n = len(produits) + 1
        cat = rng.choice(list(CATEGORIES))
        produits.append({"sku": f"SKU-{n:04d}", "libelle": f"{rng.choice(CATEGORIES[cat])} Lot {n}", "categorie": cat,
                         "poids_kg": round(rng.uniform(0.2, 25), 2), "prix_unitaire": round(rng.uniform(1.5, 450), 2),
                         "fournisseurs": [rng.choice(fournisseurs)["fournisseur_id"]],
                         "empreinte_kgco2e_unite": round(rng.uniform(0.05, 30), 2)})
    return produits


def make_route(rid, a, b, mode):
    p = MODES[mode]
    d = haversine((a["coord"]["lat"], a["coord"]["lon"]), (b["coord"]["lat"], b["coord"]["lon"])) * p["detour"]
    d = max(d, 3.0)
    duree = d / p["vitesse"] + p["fixe"] * rng.uniform(0.8, 1.2)
    cout = d * CHARGE_T * p["cout"] * rng.uniform(0.9, 1.15) + 60  # forfait chargement
    co2 = d * CHARGE_T * p["co2"]
    return {"route_id": rid, "origine": a["_id"], "destination": b["_id"], "mode": mode,
            "distance_km": round(d, 1), "duree_h": round(duree, 2), "cout_eur": round(cout, 2),
            "co2_kg": round(co2, 2), "charge_ref_t": CHARGE_T,
            "capacite_hebdo_t": rng.choice([200, 400, 800, 1500]), "actif": True}


def build_routes(sites, fournisseurs, clients):
    for s in sites:
        s["_id"] = s["site_id"]
    for f in fournisseurs:
        f["_id"] = f["fournisseur_id"]
    for c in clients:
        c["_id"] = c["client_id"]
    ports = [s for s in sites if s["type"] == "PORT"]
    ents = [s for s in sites if s["type"] == "ENTREPOT"]
    plts = [s for s in sites if s["type"] == "PLATEFORME"]

    def dist(a, b):
        return haversine((a["coord"]["lat"], a["coord"]["lon"]), (b["coord"]["lat"], b["coord"]["lon"]))

    def nearest(x, pool, k):
        return sorted((p for p in pool if p["_id"] != x["_id"]), key=lambda p: dist(x, p))[:k]

    edges = {}

    def add(a, b, modes):
        for m in modes:
            key = (a["_id"], b["_id"], m)
            if key not in edges:
                edges[key] = (a, b, m)

    def modes_between(a, b, maritime=False):
        ms = ["ROUTE"]
        if a["acces"]["rail"] and b["acces"]["rail"]:
            ms.append("RAIL")
        if a["acces"]["fluvial"] and b["acces"]["fluvial"]:
            ms.append("FLUVIAL")
        if maritime:
            ms.append("MARITIME")
        return ms

    # Fournisseurs étrangers lointains : expédient aussi vers les ports
    for f in fournisseurs:
        for e in nearest(f, ents + ports, 3):
            add(f, e, modes_between(f, e))
    # Ports <-> entrepôts
    for p in ports:
        for e in nearest(p, ents, 4):
            add(p, e, modes_between(p, e))
            add(e, p, ["ROUTE"])
    # Liaisons maritimes entre ports (cabotage)
    for p in ports:
        for q in nearest(p, ports, 2):
            add(p, q, ["MARITIME"])
    # Entrepôts -> plateformes (4 plus proches), entrepôts <-> entrepôts (2)
    for e in ents:
        for p in nearest(e, plts, 4):
            add(e, p, modes_between(e, p))
        for e2 in nearest(e, ents, 2):
            add(e, e2, modes_between(e, e2))
            add(e2, e, modes_between(e2, e))
    # Plateformes <-> plateformes (3 plus proches)
    for p in plts:
        for q in nearest(p, plts, 3):
            add(p, q, ["ROUTE"])
            add(q, p, ["ROUTE"])
    # Dernier kilomètre : chaque client desservi par 2 plateformes (1 seule pour ~15 % -> fragilité)
    for c in clients:
        k = 1 if rng.random() < 0.15 else 2
        for p in nearest(c, plts, k):
            add(p, c, ["ROUTE"])
    routes = [make_route(f"RTE-{i:05d}", a, b, m) for i, (a, b, m) in enumerate(edges.values(), 1)]
    for coll in (sites, fournisseurs, clients):
        for d in coll:
            d.pop("_id", None)
    return routes


def build_stocks(sites, produits):
    stocks = []
    ents = [s for s in sites if s["type"] == "ENTREPOT"]
    for e in ents:
        for p in rng.sample(produits, k=15):
            q = rng.randint(0, 5000)
            seuil = rng.randint(100, 800)
            doc = {"stock_id": f"STK-{e['site_id']}-{p['sku']}", "site_id": e["site_id"], "sku": p["sku"],
                   "quantite": q, "seuil_reappro": seuil, "maj": (datetime(2026, 11, 30) - timedelta(days=rng.randint(0, 20))).isoformat()}
            if p["categorie"] == "Frais":
                doc["lots"] = [{"lot": f"L{rng.randint(1000, 9999)}", "dlc": (datetime(2026, 12, 15) + timedelta(days=rng.randint(0, 20))).date().isoformat(),
                                "quantite": rng.randint(10, 500)} for _ in range(rng.randint(1, 3))]
            stocks.append(doc)
    return stocks


def build_commandes(clients, produits, sites, routes):
    ents = [s["site_id"] for s in sites if s["type"] == "ENTREPOT"]
    served_by = {}
    for r in routes:
        if r["destination"].startswith("CLI-"):
            served_by.setdefault(r["destination"], []).append(r["origine"])
    commandes = []
    start = datetime(2026, 1, 1)
    for i in range(1, 1201):
        c = rng.choice(clients)
        d = start + timedelta(days=rng.randint(0, 330), hours=rng.randint(6, 20))
        lignes = []
        for p in rng.sample(produits, k=rng.randint(1, 5)):
            q = rng.randint(1, 120)
            ligne = {"sku": p["sku"], "libelle": p["libelle"], "quantite": q, "prix_unitaire": p["prix_unitaire"],
                     "montant": round(q * p["prix_unitaire"], 2)}
            if "temperature" in p:
                ligne["temperature_controlee"] = True
            lignes.append(ligne)
        poids = round(sum(l["quantite"] * next(pp["poids_kg"] for pp in produits if pp["sku"] == l["sku"]) for l in lignes), 1)
        statut = rng.choice(STATUTS)
        mode = rng.choices(["ROUTE", "RAIL", "FLUVIAL"], weights=[75, 20, 5])[0]
        doc = {"commande_id": f"CMD-{i:05d}", "client_id": c["client_id"], "date_commande": d.isoformat(),
               "statut": statut, "lignes": lignes, "montant_total": round(sum(l["montant"] for l in lignes), 2),
               "poids_total_kg": poids, "entrepot_expedition": rng.choice(ents),
               "plateforme_livraison": rng.choice(served_by.get(c["client_id"], ["PLT-001"])),
               "transport": {"mode_principal": mode,
                             "co2_estime_kg": round(poids / 1000 * rng.uniform(150, 600) * MODES[mode]["co2"], 2)},
               "priorite": rng.choice(["standard", "standard", "express", "bas_carbone"])}
        if statut in ("LIVREE",):
            doc["livraison"] = {"date": (d + timedelta(days=rng.randint(1, 6))).isoformat(),
                                "a_l_heure": rng.random() < 0.88}
        if rng.random() < 0.08:
            doc["incident"] = {"type": rng.choice(["retard", "casse", "rupture de stock", "grève"]),
                               "description": "Incident simulé (donnée synthétique)"}
        commandes.append(doc)
    return commandes


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sites, fournisseurs, clients = build_sites()
    produits = build_produits(fournisseurs)
    routes = build_routes(sites, fournisseurs, clients)
    stocks = build_stocks(sites, produits)
    commandes = build_commandes(clients, produits, sites, routes)
    data = {"sites": sites, "fournisseurs": fournisseurs, "clients": clients, "produits": produits,
            "routes": routes, "stocks": stocks, "commandes": commandes}
    total = 0
    for name, docs in data.items():
        (DATA_DIR / f"{name}.json").write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name:12s} {len(docs):5d} documents")
        total += len(docs)
    print(f"{'TOTAL':12s} {total:5d} documents")


if __name__ == "__main__":
    main()
