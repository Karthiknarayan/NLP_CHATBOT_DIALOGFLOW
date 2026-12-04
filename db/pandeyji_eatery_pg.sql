CREATE TABLE IF NOT EXISTS food_items (
    item_id INTEGER PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS order_tracking (
    order_id INTEGER PRIMARY KEY,
    status VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL REFERENCES food_items(item_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    total_price NUMERIC(10, 2) NOT NULL,
    PRIMARY KEY (order_id, item_id)
);

INSERT INTO food_items (item_id, name, price) VALUES
    (1, 'Pav Bhaji', 6.00),
    (2, 'Chole Bhature', 7.00),
    (3, 'Pizza', 8.00),
    (4, 'Mango Lassi', 5.00),
    (5, 'Masala Dosa', 6.00),
    (6, 'Vegetable Biryani', 9.00),
    (7, 'Vada Pav', 4.00),
    (8, 'Rava Dosa', 7.00),
    (9, 'Samosa', 5.00)
ON CONFLICT (item_id) DO NOTHING;

INSERT INTO order_tracking (order_id, status) VALUES
    (40, 'delivered'),
    (41, 'in transit')
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO orders (order_id, item_id, quantity, total_price) VALUES
    (40, 1, 2, 12.00),
    (40, 3, 1, 8.00),
    (41, 4, 3, 15.00),
    (41, 6, 2, 18.00),
    (41, 9, 4, 20.00)
ON CONFLICT (order_id, item_id) DO NOTHING;

CREATE OR REPLACE FUNCTION get_total_order_price(p_order_id INTEGER)
RETURNS NUMERIC(10, 2)
LANGUAGE SQL
STABLE
AS $$
    SELECT COALESCE(SUM(total_price), -1)
    FROM orders
    WHERE order_id = p_order_id
$$;
