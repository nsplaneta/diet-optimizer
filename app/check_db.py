import sqlite3

con = sqlite3.connect("diet.db")

rows = con.execute(
    "SELECT name FROM sqlite_master WHERE type='table'"
).fetchall()

print([r[0] for r in rows])

con.close()