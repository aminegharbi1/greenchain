"""Badges et pastilles : générateurs HTML (toutes les valeurs dynamiques sont échappées)."""
from html import escape

from app.components.icons import icon
from app.components.theme import MODES, NODE_TYPES


def esc(value) -> str:
    """Échappe toute valeur destinée à du HTML personnalisé."""
    return escape(str(value), quote=True)


def badge(label, tone: str = "neutral", *, dot: bool = False, live: bool = False, icon_name: str | None = None,
          square: bool = False, mono: bool = False, title: str | None = None) -> str:
    classes = ["gc-badge", f"gc-tone-{tone}"]
    if square:
        classes.append("gc-badge--square")
    if mono:
        classes.append("gc-badge--mono")
    lead = ""
    if dot:
        lead = f'<span class="gc-dot{" gc-dot--live" if live else ""}"></span>'
    elif icon_name:
        lead = icon(icon_name)
    t = f' title="{esc(title)}"' if title else ""
    return f'<span class="{" ".join(classes)}"{t}>{lead}{esc(label)}</span>'


def mode_badge(mode: str) -> str:
    label, tone = MODES.get(mode, (mode.capitalize(), "neutral"))
    return badge(label, tone, square=True)


def mode_badges(modes) -> str:
    """Badges des modes distincts, dans l'ordre d'apparition sur l'itinéraire."""
    seen = list(dict.fromkeys(modes))
    return '<div class="gc-badges">' + "".join(mode_badge(m) for m in seen) + "</div>"


def type_badge(site_type: str) -> str:
    tone = {"FOURNISSEUR": "violet", "PORT": "info", "ENTREPOT": "green", "PLATEFORME": "warning"}.get(site_type, "muted")
    label = NODE_TYPES.get(site_type, (str(site_type).capitalize(), ""))[0]
    return badge(label, tone, square=True)


def status_badge(connected: bool) -> str:
    return badge("Connecté", "success", dot=True, live=True) if connected else badge("Hors ligne", "danger", dot=True)
