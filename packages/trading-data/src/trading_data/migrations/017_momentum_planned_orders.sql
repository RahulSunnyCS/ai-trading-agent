-- Each week's Momentum orders as decided the Friday evening before (owner, 2026-12-25). With a
-- signal delay of 1 that Friday's ranks fix the next Friday's trades, so they are calculated and
-- kept here as soon as the evening's data is in, one row per owner and week (planning again
-- replaces it). The orders the owner places are still the ones made on the order day, sized on
-- that morning's Kite holdings and prices (`momentum_orders`). Replaces tentative_orders.json.
CREATE TABLE momentum_planned_orders (
    owner        TEXT NOT NULL,
    week         DATE NOT NULL,       -- the Friday the orders are for
    made_at      TEXT NOT NULL,       -- ISO 8601, as in momentum_orders
    favourite_id TEXT,                -- NULL when nothing could be planned (the payload says why)
    payload      TEXT NOT NULL,       -- JSON, as in momentum_orders
    PRIMARY KEY (owner, week)
);
