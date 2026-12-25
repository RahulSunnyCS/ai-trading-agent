-- A new kind for momentum_lot_events: `transfer`, a move between lots with no trade behind it (one
-- lot sells what another buys, so the orders net to nothing on Kite). The ledger has written it
-- since 2026-11, but 014's CHECK refused it, so the orders run would have failed. DuckDB cannot
-- alter a CHECK constraint, so the table is rebuilt with every row kept; the columns and their
-- order are 014's.
CREATE TABLE momentum_lot_events_016 (
    owner      TEXT NOT NULL,
    group_id   TEXT NOT NULL,
    sleeve_id  TEXT NOT NULL,
    symbol     TEXT NOT NULL,
    delta      DOUBLE NOT NULL,
    booked_at  TEXT NOT NULL,
    kind       TEXT NOT NULL
                   CHECK (kind IN ('seed', 'attributed', 'assigned', 'manual', 'transfer')),
    note       TEXT
);
INSERT INTO momentum_lot_events_016
SELECT owner, group_id, sleeve_id, symbol, delta, booked_at, kind, note FROM momentum_lot_events;
DROP TABLE momentum_lot_events;
ALTER TABLE momentum_lot_events_016 RENAME TO momentum_lot_events;
