"""Asset tools: query the Mine-imator catalog so the LLM only uses names that really exist."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from ...mineimator.constants import TRANSITIONS
from ..context import get_workspace

Category = Literal["characters", "blocks", "special_blocks", "items", "biomes", "particles", "transitions"]


def list_assets(
    category: Category,
    query: Annotated[str | None, Field(description="Optional substring filter, e.g. 'zombie', 'log', 'sword'")] = None,
    limit: int = 50,
) -> dict[str, Any]:
    """List valid asset names for a category. Always check names here before adding characters, blocks or items."""
    cat = get_workspace().catalog
    q = (query or "").lower()
    if category == "characters":
        names = [c["name"] for c in cat.list_characters(query)]
    elif category == "blocks":
        names = cat.list_blocks(query, limit=limit)
    elif category == "special_blocks":
        names = cat.list_special_blocks(query)
    elif category == "items":
        names = cat.list_items(query, limit=limit)
    elif category == "biomes":
        names = [b for b in cat.list_biomes() if q in b.lower()]
    elif category == "particles":
        names = [p for p in cat.list_particle_templates() if q in p.lower()]
    else:
        names = [t for t in TRANSITIONS if q in t]
    return {"category": category, "count": len(names[:limit]), "names": names[:limit]}


def describe_character(
    model: Annotated[str, Field(description="Character model name from list_assets('characters'), e.g. 'human', 'creeper'")],
) -> dict[str, Any]:
    """Show a character's state options (e.g. variant/type), its default state, and its body-part names for posing."""
    return get_workspace().catalog.describe_character(model)


TOOLS = [list_assets, describe_character]
