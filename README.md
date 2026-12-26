# GreenChain — Sustainable Supply Chain Optimization & Carbon Intelligence Platform

Projet NoSQL (sujet 4 : optimisation d'une chaîne logistique). GreenChain combine :

- **MongoDB** pour les données métier riches et variables : 7 collections, 3 709 documents, validation `$jsonSchema`, 16 index dont 9 uniques ;
- **Neo4j** pour le réseau de transport : 9 labels, 7 types de relations, 504 nœuds, 5 939 relations ;
- **Python / NetworkX** pour les algorithmes : **Dijkstra** multicritère (coût, délai, CO2, score composite), **Yen** (k plus courts chemins), **betweenness centrality**, plus une simulation fictive de rupture ;
- **Streamlit** pour le tableau de bord, et **Docker Compose** pour le déploiement.

> Toutes les données sont **synthétiques** : entreprises, commandes, stocks et tarifs sont fictifs. Les villes et leurs coordonnées sont réelles. Les facteurs d'émission sont des hypothèses d'ordre de grandeur (voir le cahier des charges).

## Arborescence

```
greenchain/
├── config.py                      paramètres (variables d'environnement)
├── data/generate_data.py          générateur de données synthétiques -> data/json/*.json
├── mongo/schemas.py               validateurs $jsonSchema + index
├── mongo/load_mongo.py            import JSON -> MongoDB (rejouable)
├── mongo/queries.py               10 requêtes (dont 5 agrégations) + explain avant/après index
├── mongo/crud_*.py               CRUD des produits, commandes et stocks (creer, lire, modifier, supprimer)
├── neo4j_db/sync_mongo_to_neo4j.py  synchronisation MongoDB -> Neo4j avec MERGE (rejouable, sans doublons)
├── neo4j_db/queries.py            12 requêtes Cypher + PROFILE avant/après index
├── neo4j_db/nettoyage.py          efface de Neo4j ce qui n'existe plus dans MongoDB
├── analytics/graph_algorithms.py  Dijkstra, Yen, betweenness, simulation de rupture, figures
├── app/dashboard.py               tableau de bord Streamlit (9 pages)
├── scripts/run_all.py             pipeline complet
├── tests/test_algorithms.py       tests pytest
├── outputs/                       résultats JSON, figures et captures d'écran
├── Dockerfile, docker-compose.yml
└── docs/                          cahier des charges (PDF)
```

## Installation et exécution

### Option A : Docker Compose (tout-en-un)

```bash
docker compose up --build
# tableau de bord : http://localhost:8501 ; Neo4j Browser : http://localhost:7474 (neo4j / greenchain123)
```

### Option B : en local

Prérequis : Python 3.11 ou plus récent, plus MongoDB 7 et Neo4j 5 (par exemple lancés avec Docker).

```bash
docker run -d --name gc-mongo -p 27017:27017 mongo:7
docker run -d --name gc-neo4j -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/greenchain123 neo4j:5-community

pip install -r requirements.txt
python scripts/run_all.py            # génère, importe, synchronise, interroge, exécute les algorithmes
streamlit run app/dashboard.py       # http://localhost:8501
python -m pytest -q tests            # 6 tests de validation
```

Les étapes peuvent aussi être lancées une par une (voir `scripts/run_all.py`). Les algorithmes fonctionnent même sans base de données :

```bash
python analytics/graph_algorithms.py --source json --src FOU-001 --dst CLI-100
```

Variables d'environnement : `MONGO_URI`, `MONGO_DB`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `GREENCHAIN_SEED`.

## Gestion des données (CRUD)

Trois pages permettent de voir, ajouter, modifier et supprimer des documents MongoDB :

| Page | Ce qu'on peut modifier | Règles |
|---|---|---|
| Gestion des produits | Libellé et prix | Suppression refusée si le produit est dans une commande ou un stock |
| Gestion des commandes | Statut | Un seul produit par nouvelle commande ; total calculé automatiquement |
| Gestion des stocks | Quantité et seuil de réapprovisionnement | Un produit ne peut pas être deux fois dans le même entrepôt |

- **Statuts** : une commande avance dans l'ordre créée, préparée, expédiée, livrée. Elle peut sauter une étape, mais jamais revenir en arrière. Elle peut être annulée tant qu'elle n'est pas livrée. Livrée ou annulée, elle ne change plus.
- **Livraison** : le passage à « Livrée » enregistre la date du jour et la case « Livrée à l'heure », utilisées pour le taux de ponctualité.
- **Neo4j** : après chaque changement, `neo4j_db/nettoyage.py` efface ce qui est devenu inutile, puis la synchronisation est relancée. Elle utilise `MERGE`, qui ajoute et met à jour mais n'efface jamais.

### CO₂ estimé d'une nouvelle commande

```
CO₂ estimé (kg) = poids total (kg) / 1000 × 375 km × facteur du mode
```

Les facteurs, en kg de CO₂ par tonne et par km, sont ceux du générateur de données : route 0,090, rail 0,020, fluvial 0,030. Les 375 km sont une distance moyenne supposée. Exemple : 80,4 kg en rail donnent 0,0804 × 375 × 0,020 = 0,60 kg.

### Attention : les ajouts sont effacés au redémarrage

Le conteneur `app` lance `scripts/run_all.py` à chaque démarrage. Ce script recrée les collections MongoDB avec les données d'origine : **les ajouts, modifications et suppressions faits dans les pages sont perdus**. Un ajout effacé ainsi peut rester visible dans Neo4j jusqu'au prochain changement fait dans la page concernée.

Pour lancer l'application sans perdre ses changements (PowerShell) :

```powershell
docker compose stop app
docker compose run --rm --service-ports -v "${PWD}:/app" app streamlit run app/dashboard.py --server.address 0.0.0.0 --server.headless true
```

## Résultats obtenus (exécution réelle, graine 42)

**Dijkstra de FOU-001 (Strasbourg) vers CLI-100 (Poitiers)**

| Critère optimisé | Coût (€) | Délai (h) | CO2 (kg) | Sauts | Modes |
|---|---|---|---|---|---|
| Coût | 1 092,59 | 55,45 | 503,74 | 7 | route, rail, fluvial |
| Délai | 1 285,26 | 21,57 | 862,23 | 7 | route |
| CO2 | 1 475,41 | 109,30 | 341,97 | 12 | route, rail, maritime |
| Score composite (1/3 chacun) | 1 152,73 | 34,70 | 625,90 | 7 | route, rail |
| Nombre de sauts (BFS) | 1 299,82 | 22,08 | 883,34 | 7 | route |

Les résultats de Dijkstra sont validés par Bellman-Ford : les longueurs obtenues sont identiques.

**Betweenness centrality (pondérée par le délai)** : les sites les plus critiques sont PLT-023 (Poitiers, 0,073), PLT-001 (Paris, 0,069) et PLT-035 (Valence, 0,067). La corrélation de Spearman avec la centralité de degré n'est que de 0,46 : par exemple, PLT-001 n'est que 62e en degré. La betweenness révèle donc des points de passage que le degré ne voit pas.

**Simulation fictive de rupture** (300 paires fournisseur → client) : la fermeture de PLT-023 dégrade ou coupe 73 itinéraires. Celle du site de plus fort degré (PLT-008) en dégrade ou coupe 30, et celle d'un site tiré au hasard entre 7 et 17.

**Performance** : avec l'index composé, la requête MongoDB passe de `COLLSCAN` (1 200 documents examinés) à `IXSCAN` (1 document examiné). Avec l'index sur `:Client(ville)`, la requête Neo4j passe de `NodeByLabelScan` (401 db hits) à `NodeIndexSeek` (5 db hits).

## Limites

- Une commande ne diminue pas le stock : les deux collections sont gérées séparément, et la quantité disponible n'est pas vérifiée.
- Le CO₂ d'une nouvelle commande est une estimation : la distance réelle entre l'entrepôt et le client n'est pas utilisée.
- Les données sont synthétiques : les valeurs absolues de coût, de délai et de CO2 ne doivent pas être interprétées comme réelles.
- Le modèle est statique : il ne tient compte ni des capacités, ni des horaires, ni de la congestion.
- Le score composite dépend des poids choisis. Le front de Pareto n'est qu'approché par Yen.
- La betweenness exacte est en O(n·m), ce qui reste rapide ici (environ 90 ms). L'approximation k=100 retrouve 9 des 10 premiers sites en environ 25 ms.
