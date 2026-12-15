from datetime import date


def minutes(value):
    """45 -> '45 min', 90 -> '1 h 30 min'."""
    if not value:
        return ""
    hours, mins = divmod(int(value), 60)
    if hours and mins:
        return f"{hours} h {mins} min"
    return f"{hours} h" if hours else f"{mins} min"


def nice_date(value, with_year=False):
    if isinstance(value, str):
        value = date.fromisoformat(value)
    text = f"{value:%a} {value.day} {value:%b}"
    return f"{text} {value.year}" if with_year else text


def register_filters(app):
    app.jinja_env.filters["minutes"] = minutes
    app.jinja_env.filters["nice_date"] = nice_date
