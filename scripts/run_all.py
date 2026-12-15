"""Pipeline complet : génération -> MongoDB -> Neo4j -> requêtes -> algorithmes NetworkX."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS = [
    ("1/6 Génération des données synthétiques", "data/generate_data.py"),
    ("2/6 Import MongoDB ($jsonSchema + index)", "mongo/load_mongo.py"),
    ("3/6 Synchronisation MongoDB -> Neo4j (MERGE)", "neo4j_db/sync_mongo_to_neo4j.py"),
    ("4/6 Requêtes MongoDB + explain", "mongo/queries.py"),
    ("5/6 Requêtes Cypher + PROFILE", "neo4j_db/queries.py"),
    ("6/6 Algorithmes NetworkX (Dijkstra, Yen, betweenness, rupture)", "analytics/graph_algorithms.py"),
]
for title, script in STEPS:
    print(f"\n===== {title} =====", flush=True)
    subprocess.run([sys.executable, str(ROOT / script)], check=True, cwd=ROOT)
print("\nPipeline terminé. Lancer : streamlit run app/dashboard.py")
