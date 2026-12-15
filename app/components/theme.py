"""Design system GreenChain côté Python : palettes partagées, chargement du CSS, style Matplotlib."""
import logging
from functools import lru_cache
from pathlib import Path

import matplotlib
import streamlit as st

STYLES_DIR = Path(__file__).resolve().parents[1] / "styles"
CSS_FILES = ("theme.css", "layout.css", "components.css", "animations.css")

# Palette de marque (identique aux variables CSS de theme.css)
INK, INK_2, MUTED, FAINT, BORDER, SUBTLE = "#0F172A", "#334155", "#64748B", "#94A3B8", "#E2E8F0", "#F1F5F9"
PRIMARY, FOREST, MINT = "#059669", "#064E3B", "#ECFDF5"
SUCCESS, WARNING, DANGER, INFO = "#16A34A", "#D97706", "#DC2626", "#2563EB"

# Types de sites : couleurs sobres, distinctes et stables dans toute l'application
NODE_TYPES = {
    "FOURNISSEUR": ("Fournisseur", "#7C3AED"),
    "PORT": ("Port", "#0891B2"),
    "ENTREPOT": ("Entrepôt", "#059669"),
    "PLATEFORME": ("Plateforme", "#D97706"),
    "CLIENT": ("Client", "#94A3B8"),
}

# Critères d'optimisation : une couleur par critère, réutilisée sur la carte, les cartes et les tableaux
CRITERIA = {
    "cout_eur": ("Coût", "#B45309"),
    "duree_h": ("Délai", "#2563EB"),
    "co2_kg": ("CO₂", "#047857"),
    "score": ("Score composite", "#0F172A"),
    "sauts_bfs": ("Nb de sauts (BFS)", "#64748B"),
}

# Modes de transport -> ton de badge
MODES = {"ROUTE": ("Route", "neutral"), "RAIL": ("Rail", "info"), "FLUVIAL": ("Fluvial", "violet"),
         "MARITIME": ("Maritime", "green")}

# Statuts de commande -> (libellé, couleur)
ORDER_STATUS = {
    "LIVREE": ("Livrée", "#16A34A"),
    "EXPEDIEE": ("Expédiée", "#2563EB"),
    "PREPAREE": ("Préparée", "#7C3AED"),
    "CREEE": ("Créée", "#94A3B8"),
    "ANNULEE": ("Annulée", "#DC2626"),
}


@lru_cache(maxsize=1)
def _css() -> str:
    return "\n".join((STYLES_DIR / f).read_text(encoding="utf-8") for f in CSS_FILES)


def apply_theme() -> None:
    """Injecte les feuilles de style du design system (une seule balise <style>)."""
    st.html(f"<style>{_css()}</style>")
    apply_matplotlib_style()


def apply_matplotlib_style() -> None:
    """Style Matplotlib commun à toutes les figures (fond blanc, grilles légères, typographie homogène)."""
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # polices de secours silencieuses
    matplotlib.rcParams.update({
        "figure.facecolor": "#FFFFFF",
        "figure.dpi": 110,
        "savefig.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "axes.edgecolor": BORDER,
        "axes.labelcolor": MUTED,
        "axes.titlecolor": INK,
        "axes.titlesize": 10,
        "axes.titleweight": "semibold",
        "axes.labelsize": 8.5,
        "axes.grid": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.color": SUBTLE,
        "grid.linewidth": .8,
        "text.color": INK,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.frameon": True,
        "legend.framealpha": .95,
        "legend.edgecolor": BORDER,
        "legend.fontsize": 7.5,
        "font.family": ["Inter", "Segoe UI", "DejaVu Sans", "sans-serif"],
        "font.size": 9,
    })
