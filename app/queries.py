CREATE_ORDERS_TABLE = """
    CREATE TABLE IF NOT EXISTS orders (
        id SERIAL PRIMARY KEY,
        total_amount DECIMAL(10, 2) NOT NULL CHECK (total_amount > 0),
        paid_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00 CHECK (paid_amount >= 0),
        status VARCHAR(20) NOT NULL DEFAULT 'UNPAID'
    )
"""

CREATE_PAYMENTS_TABLE = """
    CREATE TABLE IF NOT EXISTS payments (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        amount DECIMAL(10, 2) NOT NULL CHECK (amount > 0),
        type VARCHAR(20) NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
        external_transaction_id VARCHAR(255),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
"""

CREATE_INDEX_PAYMENTS_ORDER = """
    CREATE INDEX IF NOT EXISTS idx_payments_order_id ON payments(order_id)
"""

GET_ORDER_LOCK = """
    SELECT id, total_amount, paid_amount, status 
    FROM orders 
    WHERE id = $1 
    FOR UPDATE
"""

GET_ORDER = """
    SELECT id, total_amount, paid_amount, status 
    FROM orders 
    WHERE id = $1
"""

INSERT_PAYMENT = """
    INSERT INTO payments (order_id, amount, type, status, external_transaction_id)
    VALUES ($1, $2, $3, $4, $5)
    RETURNING id, order_id, amount, type, status, external_transaction_id
"""

UPDATE_PAYMENT_STATUS = """
    UPDATE payments 
    SET status = $1 
    WHERE id = $2 AND status = $3
    RETURNING id, order_id, amount, type, status, external_transaction_id
"""

GET_PAYMENT_LOCK = """
    SELECT id, order_id, amount, type, status, external_transaction_id 
    FROM payments 
    WHERE id = $1 
    FOR UPDATE
"""

CALCULATE_PAID_AMOUNT = """
    SELECT COALESCE(SUM(amount), 0) 
    FROM payments 
    WHERE order_id = $1 AND status = 'SUCCESS'
"""

UPDATE_ORDER_STATUS = """
    UPDATE orders 
    SET paid_amount = $1, status = $2 
    WHERE id = $3
"""