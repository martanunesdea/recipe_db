DROP TABLE IF EXISTS meals;
DROP TABLE IF EXISTS recipes;
DROP TABLE IF EXISTS ingredients;
DROP TABLE IF EXISTS users;

-- One account may be shared by a household (e.g. two people using one login).
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password TEXT NOT NULL,
  household_size INTEGER NOT NULL DEFAULT 2 CHECK (household_size BETWEEN 1 AND 20),
  units TEXT NOT NULL DEFAULT 'metric' CHECK (units IN ('metric', 'imperial')),
  week_start TEXT NOT NULL DEFAULT 'monday' CHECK (week_start IN ('monday', 'sunday')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Each account has its own private recipe collection.
CREATE TABLE recipes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  ingredients TEXT NOT NULL,
  instructions TEXT NOT NULL,
  tags TEXT NOT NULL DEFAULT '',
  prep_minutes INTEGER,
  cook_minutes INTEGER,
  servings INTEGER,
  diet TEXT NOT NULL DEFAULT '',
  suggested_meal TEXT NOT NULL DEFAULT 'any' CHECK (suggested_meal IN ('any', 'lunch', 'dinner')),
  season TEXT NOT NULL DEFAULT '',  -- free text, e.g. "summer, autumn" or "december"
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_recipes_user ON recipes (user_id);

-- Calendar: one row per entry. A date + meal type can hold several entries; when their
-- makes_for adds up to less than the household size, the slot still needs planning.
-- Every entry has a title ("Carrot traybake", "Leftovers", "Eating out"); it is linked to a
-- recipe when the title is one of the user's recipes.
CREATE TABLE meals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  date TEXT NOT NULL,  -- YYYY-MM-DD
  meal_type TEXT NOT NULL CHECK (meal_type IN ('lunch', 'dinner')),
  recipe_id INTEGER REFERENCES recipes (id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  makes_for INTEGER NOT NULL DEFAULT 1 CHECK (makes_for BETWEEN 1 AND 20),
  cooked INTEGER NOT NULL DEFAULT 1 CHECK (cooked IN (0, 1)),  -- planned counts as cooked unless changed
  leftover_of INTEGER REFERENCES meals (id) ON DELETE SET NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_meals_user_date ON meals (user_id, date);
CREATE INDEX idx_meals_recipe ON meals (recipe_id);

PRAGMA user_version = 2;
