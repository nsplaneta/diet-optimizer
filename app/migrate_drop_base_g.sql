PRAGMA foreign_keys=OFF;
BEGIN TRANSACTION;

-- 1) nuova tabella senza base_g
CREATE TABLE shake_items_new (
    id INTEGER NOT NULL PRIMARY KEY,
    shake_id INTEGER NOT NULL,
    ingredient_id INTEGER NOT NULL,
    min_g REAL NOT NULL DEFAULT 0.0,
    max_g REAL NOT NULL DEFAULT 10000.0,
    CONSTRAINT uq_shake_ingredient UNIQUE (shake_id, ingredient_id),
    FOREIGN KEY(shake_id) REFERENCES shakes(id),
    FOREIGN KEY(ingredient_id) REFERENCES ingredients(id)
);

-- 2) copia dati (base_g ignorato)
INSERT INTO shake_items_new (id, shake_id, ingredient_id, min_g, max_g)
SELECT id, shake_id, ingredient_id, min_g, max_g
FROM shake_items;

-- 3) drop vecchia tabella e rinomina
DROP TABLE shake_items;
ALTER TABLE shake_items_new RENAME TO shake_items;

COMMIT;
PRAGMA foreign_keys=ON;