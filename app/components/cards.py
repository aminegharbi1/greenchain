"""Cartes, KPI, en-têtes, callouts et états vides du design system GreenChain."""
from contextlib import contextmanager
from dataclasses import dataclass

import streamlit as st

from app.components.badges import esc
from app.components.icons import icon


def html(markup: str) -> None:
    """Affiche un fragment HTML du design system (aucun script ; données échappées en amont)."""
    st.html(markup)


def fmt(value, decimals: int = 0) -> str:
    """Format numérique français : espace fine insécable pour les milliers, virgule décimale."""
    if value is None:
        return "—"
    s = f"{value:,.{decimals}f}"
    return s.replace(",", " ").replace(".", ",")


# ---------------------------------------------------------------------------
# En-tête de page
# ---------------------------------------------------------------------------
def page_header(eyebrow: str, title: str, description: str = "", aside: str = "") -> None:
    """`aside` est un fragment HTML déjà construit (badges)."""
    desc = f'<p class="gc-page-head__desc">{esc(description)}</p>' if description else ""
    side = f'<div class="gc-page-head__aside">{aside}</div>' if aside else ""
    html(f'<div class="gc-page-head"><div><div class="gc-page-head__eyebrow">{esc(eyebrow)}</div>'
         f'<h1 class="gc-page-head__title">{esc(title)}</h1>{desc}</div>{side}</div>')


# ---------------------------------------------------------------------------
# Cartes
# ---------------------------------------------------------------------------
@contextmanager
def card(key: str, title: str | None = None, subtitle: str | None = None, *, icon_name: str | None = None,
         tone: str = "green", aside: str = ""):
    """Conteneur carte (fond blanc, bordure fine). La clé doit être unique sur la page."""
    with st.container(key=f"gc-card-{key}"):
        if title:
            card_header(title, subtitle, icon_name=icon_name, tone=tone, aside=aside)
        yield


@contextmanager
def panel(key: str, title: str | None = None, subtitle: str | None = None, *, icon_name: str | None = None):
    """Panneau de configuration (même apparence qu'une carte, sans effet de survol)."""
    with st.container(key=f"gc-panel-{key}"):
        if title:
            card_header(title, subtitle, icon_name=icon_name)
        yield


def card_header(title: str, subtitle: str | None = None, *, icon_name: str | None = None, tone: str = "green",
                aside: str = "") -> None:
    ic = (f'<span class="gc-card-head__icon gc-tone-{tone}" style="background:var(--tone-bg);color:var(--tone)">'
          f'{icon(icon_name)}</span>') if icon_name else ""
    sub = f'<p class="gc-card-head__sub">{esc(subtitle)}</p>' if subtitle else ""
    html(f'<div class="gc-card-head"><div class="gc-card-head__lead">{ic}<div>'
         f'<h3 class="gc-card-head__title">{esc(title)}</h3>{sub}</div></div>{aside}</div>')


# ---------------------------------------------------------------------------
# KPI
# ---------------------------------------------------------------------------
@dataclass
class Kpi:
    label: str
    value: str
    unit: str = ""
    meta: str = ""            # texte simple (échappé)
    meta_html: str = ""       # fragment HTML déjà construit (badges)
    icon_name: str = "activity"
    tone: str = "green"
    off: bool = False         # valeur indisponible (base hors ligne)
    accent: bool = False


def kpi_html(k: Kpi) -> str:
    cls = "gc-kpi" + (" gc-kpi--off" if k.off else "") + (" gc-kpi--accent" if k.accent else "")
    unit = f'<span class="gc-kpi__unit">{esc(k.unit)}</span>' if k.unit else ""
    meta = k.meta_html or (esc(k.meta) if k.meta else "")
    return (f'<div class="{cls} gc-tone-{k.tone}"><div class="gc-kpi__head"><span class="gc-kpi__icon">'
            f'{icon(k.icon_name)}</span><span class="gc-kpi__label">{esc(k.label)}</span></div>'
            f'<div class="gc-kpi__value">{esc(k.value)}{unit}</div>'
            f'{f"<div class=gc-kpi__meta>{meta}</div>" if meta else ""}</div>')


def kpi_grid(items: list[Kpi], min_width: int = 190) -> None:
    html(f'<div class="gc-kpi-grid" style="grid-template-columns:repeat(auto-fit,minmax({int(min_width)}px,1fr))">'
         + "".join(kpi_html(k) for k in items) + "</div>")


# ---------------------------------------------------------------------------
# Statistiques compactes, callouts, états vides
# ---------------------------------------------------------------------------
def stats_html(items: list[tuple]) -> str:
    """items : (libellé, valeur, unité[, delta_texte, ton])."""
    cells = []
    for it in items:
        label, value, unit = it[0], it[1], it[2]
        delta = ""
        if len(it) > 3 and it[3]:
            delta = f'<div class="gc-stat__delta gc-tone-{it[4] if len(it) > 4 else "muted"}">{esc(it[3])}</div>'
        cells.append(f'<div class="gc-stat"><div class="gc-stat__label">{esc(label)}</div>'
                     f'<div class="gc-stat__value">{esc(value)}<small>{esc(unit)}</small></div>{delta}</div>')
    return '<div class="gc-stats">' + "".join(cells) + "</div>"


def callout(body_html: str, tone: str = "info", icon_name: str = "info", title: str | None = None) -> None:
    """`body_html` doit être construit avec des valeurs échappées."""
    t = f'<div class="gc-callout__title">{esc(title)}</div>' if title else ""
    html(f'<div class="gc-callout gc-tone-{tone}"><span class="gc-callout__icon">{icon(icon_name)}</span>'
         f'<div>{t}{body_html}</div></div>')


def empty_state(title: str, text_html: str, *, icon_name: str = "database", tone: str = "muted") -> None:
    html(f'<div class="gc-empty"><div class="gc-empty__icon gc-tone-{tone}">{icon(icon_name)}</div>'
         f'<div class="gc-empty__title">{esc(title)}</div><div class="gc-empty__text">{text_html}</div></div>')


def skeleton(height: int = 220) -> str:
    return f'<div class="gc-skeleton" style="height:{int(height)}px"></div>'
