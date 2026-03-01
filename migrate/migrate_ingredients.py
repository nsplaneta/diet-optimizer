import sqlite3
from pathlib import Path

OLD_DB = Path("diet-copy.db")
NEW_DB = Path("diet.db")

def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None

def main():
    if not OLD_DB.exists():
        raise FileNotFoundError(f"Old DB not found: {OLD_DB.resolve()}")
    if not NEW_DB.exists():
        raise FileNotFoundError(f"New DB not found: {NEW_DB.resolve()}")

    old = sqlite3.connect(str(OLD_DB))
    new = sqlite3.connect(str(NEW_DB))

    try:
        old.row_factory = sqlite3.Row
        new.execute("PRAGMA foreign_keys = ON;")

        # Sanity checks
        if not table_exists(old, "ingredients"):
            raise RuntimeError("Old DB has no 'ingredients' table.")
        if not table_exists(new, "ingredients"):
            raise RuntimeError("New DB has no 'ingredients' table.")

        old_rows = old.execute("""
            SELECT id, name, kcal_per_g, protein_per_g, carbs_per_g, fat_per_g
            FROM ingredients
            ORDER BY id
        """).fetchall()

        if not old_rows:
            print("No ingredients found in old DB.")
            return

        inserted = 0
        updated = 0

        for r in old_rows:
            try:
                # Try to preserve the same ID
                new.execute("""
                    INSERT INTO ingredients (id, name, kcal_per_g, protein_per_g, carbs_per_g, fat_per_g)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (r["id"], r["name"], r["kcal_per_g"], r["protein_per_g"], r["carbs_per_g"], r["fat_per_g"]))
                inserted += 1

            except sqlite3.IntegrityError:
                # If conflict, try updating by name
                cur = new.execute("""
                    UPDATE ingredients
                    SET kcal_per_g = ?,
                        protein_per_g = ?,
                        carbs_per_g = ?,
                        fat_per_g = ?
                    WHERE name = ?
                """, (r["kcal_per_g"], r["protein_per_g"], r["carbs_per_g"], r["fat_per_g"], r["name"]))

                if cur.rowcount > 0:
                    updated += 1
                else:
                    # If the conflict was on ID but name doesn't exist, insert without specifying ID
                    new.execute("""
                        INSERT INTO ingredients (name, kcal_per_g, protein_per_g, carbs_per_g, fat_per_g)
                        VALUES (?, ?, ?, ?, ?)
                    """, (r["name"], r["kcal_per_g"], r["protein_per_g"], r["carbs_per_g"], r["fat_per_g"]))
                    inserted += 1

        new.commit()

        # Optional: just print the max id (no sqlite_sequence usage)
        max_id = new.execute("SELECT MAX(id) FROM ingredients").fetchone()[0]
        total = new.execute("SELECT COUNT(*) FROM ingredients").fetchone()[0]

        print(f"Done. Inserted: {inserted}, Updated: {updated}")
        print(f"New DB -> ingredients: {total}, max(id): {max_id}")

    finally:
        old.close()
        new.close()

if __name__ == "__main__":
    main()