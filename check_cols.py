import sqlite3

con = sqlite3.connect("diet.db")

print("Tables:")
print([r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")])

print("\nshake_items columns:")
print([c[1] for c in con.execute("PRAGMA table_info(shake_items)")])

con.close()