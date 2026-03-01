import sqlite3
from pathlib import Path

DB = Path("diet-copy.db")

def table_exists(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone() is not None

def dump_table(conn, name: str, limit: int = 200):
    print("\n" + "=" * 80)
    print(f"TABLE: {name}")
    print("=" * 80)

    cols = conn.execute(f"PRAGMA table_info({name})").fetchall()
    col_names = [c[1] for c in cols]
    print("COLUMNS:", ", ".join(col_names))

    cnt = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    print("ROWS:", cnt)

    rows = conn.execute(f"SELECT * FROM {name} LIMIT {limit}").fetchall()
    if not rows:
        print("(empty)")
        return

    # Print rows in a compact readable way
    for r in rows:
        print(dict(zip(col_names, r)))

def main():
    if not DB.exists():
        raise FileNotFoundError(f"DB not found: {DB.resolve()}")

    conn = sqlite3.connect(str(DB))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        # List tables
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()]

        print("DB:", DB.resolve())
        print("TABLES:", tables)

        # Common old tables
        for t in ["ingredients", "shakes", "shake_items"]:
            if table_exists(conn, t):
                dump_table(conn, t, limit=200)

        # If your DB uses different table names, dump everything
        # Uncomment if needed:
        # for t in tables:
        #     dump_table(conn, t, limit=200)

        # Helpful joined view (shake + items + ingredient names)
        if table_exists(conn, "shakes") and table_exists(conn, "shake_items") and table_exists(conn, "ingredients"):
            print("\n" + "=" * 80)
            print("VIEW: shakes with items (joined)")
            print("=" * 80)
            q = """
            SELECT
                s.id AS shake_id,
                s.name AS shake_name,
                s.target_kcal, s.target_protein, s.target_carbs, s.target_fat,
                s.w_kcal, s.w_protein, s.w_carbs, s.w_fat,
                si.ingredient_id,
                i.name AS ingredient_name,
                si.min_g, si.max_g
            FROM shakes s
            LEFT JOIN shake_items si ON si.shake_id = s.id
            LEFT JOIN ingredients i ON i.id = si.ingredient_id
            ORDER BY s.id, i.name
            """
            rows = conn.execute(q).fetchall()
            cols = [d[0] for d in conn.execute("SELECT 1").description]  # dummy, ignore
            # We’ll just print tuples with labels:
            for row in rows[:400]:
                print(row)

    finally:
        conn.close()

if __name__ == "__main__":
    main()