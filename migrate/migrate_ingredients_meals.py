import sqlite3
from pathlib import Path

OLD_DB = Path("diet-copy.db")
NEW_DB = Path("diet.db")


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone() is not None


def infer_day_type(old_name: str) -> str:
    n = (old_name or "").lower()
    if "riposo" in n:
        return "rest"
    if "training" in n or "traning" in n:
        return "training"
    return "training"


def normalize_meal_name(old_name: str) -> str:
    """
    Regola che avevamo definito:
    - "Riposo X" -> "Shake X"
    - "Training X" -> "Shake X"
    - gestisce typo "Traning"
    - mantiene suffissi tipo " - 1.5%"
    """
    n = (old_name or "").strip()

    if n.startswith("Traning "):
        n = "Training " + n[len("Traning "):]

    if n.startswith("Riposo "):
        return "Shake " + n[len("Riposo "):]
    if n.startswith("Training "):
        return "Shake " + n[len("Training "):]

    return f"Shake {n}" if n else "Shake"


def main():
    if not OLD_DB.exists():
        raise FileNotFoundError(f"Old DB not found: {OLD_DB.resolve()}")
    if not NEW_DB.exists():
        raise FileNotFoundError(f"New DB not found: {NEW_DB.resolve()}")

    old = sqlite3.connect(str(OLD_DB))
    new = sqlite3.connect(str(NEW_DB))

    try:
        old.row_factory = sqlite3.Row
        new.row_factory = sqlite3.Row
        new.execute("PRAGMA foreign_keys = ON;")

        # ---- checks old schema
        if not table_exists(old, "ingredients"):
            raise RuntimeError("Old DB missing table: ingredients")

        # old can be shakes or meals (legacy)
        old_meals_table = None
        if table_exists(old, "shakes"):
            old_meals_table = "shakes"
        elif table_exists(old, "meals"):
            old_meals_table = "meals"
        else:
            raise RuntimeError("Old DB missing table: shakes (or meals)")

        # ---- checks new schema
        for t in ["ingredients", "meals"]:
            if not table_exists(new, t):
                raise RuntimeError(f"New DB missing table: {t}")

        # optimized tables might exist
        has_opt_items = table_exists(new, "optimized_meal_items")
        has_opts = table_exists(new, "optimized_meals")

        # ---- 0) wipe new DB (safe order)
        if has_opt_items:
            new.execute("DELETE FROM optimized_meal_items")
        if has_opts:
            new.execute("DELETE FROM optimized_meals")
        new.execute("DELETE FROM meals")
        new.execute("DELETE FROM ingredients")
        new.commit()

        # ---- 1) migrate ingredients
        old_ings = old.execute("""
            SELECT id, name, kcal_per_g, protein_per_g, carbs_per_g, fat_per_g
            FROM ingredients
            ORDER BY id
        """).fetchall()

        ing_inserted = 0
        for r in old_ings:
            new.execute("""
                INSERT INTO ingredients (id, name, kcal_per_g, protein_per_g, carbs_per_g, fat_per_g)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                int(r["id"]),
                str(r["name"]),
                float(r["kcal_per_g"]),
                float(r["protein_per_g"]),
                float(r["carbs_per_g"]),
                float(r["fat_per_g"]),
            ))
            ing_inserted += 1

        new.commit()

        # ---- 2) migrate shakes -> meals (NO ITEMS)
        # we assume old table has: id, name, target_kcal, target_protein, target_carbs, target_fat
        # If your old table uses different column names, tell me and I adapt.
        old_meals = old.execute(f"""
            SELECT id, name, target_kcal, target_protein, target_carbs, target_fat
            FROM {old_meals_table}
            ORDER BY id
        """).fetchall()

        meals_inserted = 0
        for r in old_meals:
            old_name = str(r["name"] or "")
            day_type = infer_day_type(old_name)
            new_name = normalize_meal_name(old_name)

            new.execute("""
                INSERT INTO meals (name, day_type, target_kcal, target_protein, target_carbs, target_fat)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                new_name,
                day_type,
                float(r["target_kcal"]),
                float(r["target_protein"]),
                float(r["target_carbs"]),
                float(r["target_fat"]),
            ))
            meals_inserted += 1

        new.commit()

        # ---- report
        tot_ings = new.execute("SELECT COUNT(*) AS c FROM ingredients").fetchone()["c"]
        tot_meals = new.execute("SELECT COUNT(*) AS c FROM meals").fetchone()["c"]

        print("Migration completed.")
        print(f"Ingredients inserted: {ing_inserted} (total now {tot_ings})")
        print(f"Meals inserted: {meals_inserted} (total now {tot_meals})")

    finally:
        old.close()
        new.close()


if __name__ == "__main__":
    main()