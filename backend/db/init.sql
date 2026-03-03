-- ============================================================
-- E-Commerce Analytics Platform — PostgreSQL Schema
-- Maps Instacart dataset structure to production e-commerce tables
-- ============================================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- USERS
-- ============================================================
CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    email           VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name       VARCHAR(255),
    is_active       BOOLEAN DEFAULT TRUE,
    is_admin        BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE user_profiles (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    avatar_url      VARCHAR(512),
    phone           VARCHAR(50),
    address_line1   VARCHAR(255),
    address_line2   VARCHAR(255),
    city            VARCHAR(100),
    state           VARCHAR(100),
    zip_code        VARCHAR(20),
    country         VARCHAR(100) DEFAULT 'US',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- PRODUCT HIERARCHY (maps to Instacart aisles/departments)
-- ============================================================
CREATE TABLE departments (
    department_id   INTEGER PRIMARY KEY,  -- matches Instacart department_id
    department      VARCHAR(255) NOT NULL
);

CREATE TABLE aisles (
    aisle_id        INTEGER PRIMARY KEY,  -- matches Instacart aisle_id
    aisle           VARCHAR(255) NOT NULL
);

CREATE TABLE products (
    product_id      INTEGER PRIMARY KEY,  -- matches Instacart product_id
    product_name    VARCHAR(512) NOT NULL,
    aisle_id        INTEGER REFERENCES aisles(aisle_id),
    department_id   INTEGER REFERENCES departments(department_id),
    price           NUMERIC(10, 2) DEFAULT 0.00,
    image_url       VARCHAR(512),
    description     TEXT,
    stock_quantity  INTEGER DEFAULT 100,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- ORDERS (maps to Instacart orders + order_products)
-- ============================================================
CREATE TABLE orders (
    order_id        INTEGER PRIMARY KEY,  -- matches Instacart order_id
    user_id         INTEGER NOT NULL REFERENCES users(id),
    order_number    INTEGER,              -- Instacart order_number
    order_dow       SMALLINT,             -- day of week (0=Sunday)
    order_hour      SMALLINT,             -- hour of day (0-23)
    days_since_prior REAL,                -- days since last order
    status          VARCHAR(50) DEFAULT 'completed',
    total_amount    NUMERIC(12, 2) DEFAULT 0.00,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE order_items (
    id                  SERIAL PRIMARY KEY,
    order_id            INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    product_id          INTEGER NOT NULL REFERENCES products(product_id),
    add_to_cart_order   INTEGER,          -- Instacart add_to_cart_order
    reordered           BOOLEAN DEFAULT FALSE,
    quantity            INTEGER DEFAULT 1,
    unit_price          NUMERIC(10, 2) DEFAULT 0.00,
    created_at          TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- CART (live shopping cart)
-- ============================================================
CREATE TABLE cart_items (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    quantity        INTEGER NOT NULL DEFAULT 1,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, product_id)
);

-- ============================================================
-- USER EVENTS (clickstream for analytics pipeline)
-- ============================================================
CREATE TABLE user_events (
    id              BIGSERIAL PRIMARY KEY,
    user_id         INTEGER REFERENCES users(id),
    session_id      VARCHAR(255),
    event_type      VARCHAR(50) NOT NULL,  -- 'view', 'click', 'add_to_cart', 'purchase', 'search'
    event_data      JSONB DEFAULT '{}',    -- flexible payload
    page_url        VARCHAR(512),
    product_id      INTEGER REFERENCES products(product_id),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- INVENTORY MOVEMENTS (for supply chain analytics)
-- ============================================================
CREATE TABLE inventory_movements (
    id              BIGSERIAL PRIMARY KEY,
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    movement_type   VARCHAR(50) NOT NULL,  -- 'restock', 'sale', 'adjustment', 'return'
    quantity         INTEGER NOT NULL,      -- positive=in, negative=out
    reference_id    INTEGER,               -- order_id or restock batch
    notes           TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- INDEXES for query performance
-- ============================================================

-- Users
CREATE INDEX idx_users_email ON users(email);

-- Products
CREATE INDEX idx_products_aisle ON products(aisle_id);
CREATE INDEX idx_products_department ON products(department_id);
CREATE INDEX idx_products_active ON products(is_active) WHERE is_active = TRUE;

-- Orders
CREATE INDEX idx_orders_user ON orders(user_id);
CREATE INDEX idx_orders_user_created ON orders(user_id, created_at DESC);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_dow_hour ON orders(order_dow, order_hour);

-- Order items
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_order_items_product ON order_items(product_id);

-- Cart
CREATE INDEX idx_cart_user ON cart_items(user_id);

-- Events (high-volume — indexes are critical)
CREATE INDEX idx_events_user ON user_events(user_id);
CREATE INDEX idx_events_type ON user_events(event_type);
CREATE INDEX idx_events_user_created ON user_events(user_id, created_at DESC);
CREATE INDEX idx_events_product ON user_events(product_id);
CREATE INDEX idx_events_session ON user_events(session_id);

-- Inventory
CREATE INDEX idx_inventory_product ON inventory_movements(product_id);
CREATE INDEX idx_inventory_type ON inventory_movements(movement_type);
CREATE INDEX idx_inventory_created ON inventory_movements(created_at DESC);

-- ============================================================
-- PUBLICATION for Debezium CDC
-- ============================================================
CREATE PUBLICATION dbz_publication FOR TABLE
    users,
    products,
    orders,
    order_items,
    user_events,
    inventory_movements;

-- ============================================================
-- Updated_at trigger function
-- ============================================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_user_profiles_updated_at
    BEFORE UPDATE ON user_profiles
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_products_updated_at
    BEFORE UPDATE ON products
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_cart_items_updated_at
    BEFORE UPDATE ON cart_items
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
