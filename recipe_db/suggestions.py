"""Pick recipes to suggest for the coming week, from what has (and hasn't) been eaten.

Kept free of Flask and SQL so it can be tested and tuned on its own. The thresholds come
from config.py (SUGGEST_*).
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december")


def season_of(day: date) -> str:
    """Meteorological seasons, northern hemisphere."""
    return ("winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer",
            "autumn", "autumn", "autumn", "winter")[day.month - 1]


def in_season(season_text: str, day: date) -> bool:
    """True if a recipe's free-text season ("summer, autumn", "december", "christmas")
    fits the given day."""
    text = (season_text or "").lower()
    if not text:
        return False
    month = MONTHS[day.month - 1]
    words = {season_of(day), month, month[:3]}
    if day.month == 12:
        words.add("christmas")
    if season_of(day) == "autumn":
        words.add("fall")
    return any(w in text for w in words)


@dataclass
class Suggestion:
    recipe: dict
    reason: str
    seasonal: bool
    last_eaten: Optional[date] = None
    distance: int = 0  # days from the same date last year


@dataclass
class Suggestions:
    has_history: bool
    groups: Dict[str, List[Suggestion]] = field(default_factory=dict)

    @property
    def empty(self):
        return not any(self.groups.values())


def build_suggestions(
    recipes: Iterable[dict],
    eaten: Iterable[tuple],
    planned_ids: Iterable[int],
    today: date,
    recent_days: int = 14,
    stale_days: int = 42,
    last_year_window: int = 21,
    limit: int = 6,
) -> Suggestions:
    """
    recipes      -- the user's recipes (dicts with at least id, title, season)
    eaten        -- (recipe_id, date) for every past meal that was cooked/eaten
    planned_ids  -- recipe ids already on the calendar from today onwards (not suggested again)
    """
    recipes = list(recipes)
    eaten = [(rid, d) for rid, d in eaten if rid is not None and d <= today]
    if not eaten:
        return Suggestions(has_history=False)

    dates_by_recipe: Dict[int, List[date]] = {}
    for rid, d in eaten:
        dates_by_recipe.setdefault(rid, []).append(d)

    recent_cutoff = today - timedelta(days=recent_days)
    stale_cutoff = today - timedelta(days=stale_days)
    anniversary = today - timedelta(days=365)
    planned = set(planned_ids)

    def excluded(rid):
        last = max(dates_by_recipe.get(rid, [date.min]))
        return rid in planned or last > recent_cutoff

    last_year, stale, untried = [], [], []
    for r in recipes:
        rid = r["id"]
        if excluded(rid):
            continue
        seasonal = in_season(r.get("season", ""), today)
        dates = dates_by_recipe.get(rid)
        if not dates:
            untried.append(Suggestion(r, "Not on the calendar yet", seasonal))
            continue
        last = max(dates)
        near = [d for d in dates if abs((d - anniversary).days) <= last_year_window]
        if near:
            closest = min(near, key=lambda d: abs((d - anniversary).days))
            last_year.append(Suggestion(
                r, f"Eaten {closest.day} {closest:%b %Y}", seasonal, last,
                distance=abs((closest - anniversary).days),
            ))
        elif last <= stale_cutoff:
            weeks = (today - last).days // 7
            stale.append(Suggestion(r, f"Last eaten {weeks} weeks ago", seasonal, last))

    last_year.sort(key=lambda s: (not s.seasonal, s.distance))
    stale.sort(key=lambda s: (not s.seasonal, s.last_eaten))
    untried.sort(key=lambda s: (not s.seasonal, s.recipe["title"].lower()))

    return Suggestions(
        has_history=True,
        groups={
            "This time last year": last_year[:limit],
            "Not had for a while": stale[:limit],
            "Not tried yet": untried[:limit],
        },
    )
