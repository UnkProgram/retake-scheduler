"""Отрисовка HTML-шаблонов (Jinja2) без привязки к веб-фреймворку."""
from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

_TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES)),
    autoescape=select_autoescape(["html"]),
)


def render_template(name: str, **context: object) -> str:
    """Возвращает HTML страницы по имени шаблона и контексту."""
    return _env.get_template(name).render(**context)
