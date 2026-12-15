"""Default settings. Override any of them with environment variables prefixed FLASK_,
e.g. FLASK_SECRET_KEY=... or FLASK_DATABASE=/path/to/db.sqlite (see README)."""

# Must be overridden (FLASK_SECRET_KEY) anywhere other than local development.
SECRET_KEY = "dev"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# Set FLASK_SESSION_COOKIE_SECURE=true once the app is served over HTTPS.
SESSION_COOKIE_SECURE = False

# pbkdf2 rather than Werkzeug's scrypt default: scrypt is missing from some Python builds.
PASSWORD_HASH_METHOD = "pbkdf2:sha256"

# --- Meal suggestions: tweak these to change how suggestions are picked. ---
# Recipes eaten within this many days are not suggested.
SUGGEST_RECENT_DAYS = 14
# A recipe counts as "not had for a while" once its last outing is this many days ago.
SUGGEST_STALE_DAYS = 42
# "This time last year" looks this many days either side of today's date a year ago.
SUGGEST_LAST_YEAR_WINDOW_DAYS = 21
# Maximum recipes shown in each suggestion group.
SUGGEST_LIMIT = 6
