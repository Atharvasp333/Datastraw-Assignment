-- Aura Skincare schema. Safe to run repeatedly (everything is IF NOT EXISTS).

CREATE TABLE IF NOT EXISTS orders (
    order_id             TEXT PRIMARY KEY,
    customer_name        TEXT        NOT NULL,
    phone_last4          CHAR(4)     NOT NULL CHECK (phone_last4 ~ '^[0-9]{4}$'),
    item                 TEXT        NOT NULL,
    value_inr            INTEGER     NOT NULL CHECK (value_inr > 0),
    payment_method       TEXT        NOT NULL CHECK (payment_method IN ('Prepaid', 'COD')),
    status               TEXT        NOT NULL CHECK (status IN
                             ('Processing', 'Shipped', 'Out for Delivery', 'Delivered', 'Cancelled')),
    carrier              TEXT,
    tracking_id          TEXT,
    ordered_at           TIMESTAMPTZ NOT NULL,
    expected_delivery_at TIMESTAMPTZ,
    delivered_at         TIMESTAMPTZ,
    cancelled_at         TIMESTAMPTZ,
    notes                TEXT,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Exactly one row: the id column can only ever be 1.
CREATE TABLE IF NOT EXISTS settings (
    id                  SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    speed               REAL NOT NULL DEFAULT 1.0 CHECK (speed BETWEEN 0.7 AND 1.3),
    tone                TEXT NOT NULL DEFAULT 'Friendly'
                            CHECK (tone IN ('Friendly', 'Formal', 'Empathetic')),
    voice               TEXT NOT NULL DEFAULT 'default',
    language            TEXT NOT NULL DEFAULT 'Auto'
                            CHECK (language IN ('Auto', 'English', 'Hindi', 'Hinglish')),
    reply_length        TEXT NOT NULL DEFAULT 'Short' CHECK (reply_length IN ('Short', 'Detailed')),
    custom_instructions TEXT NOT NULL DEFAULT '',
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

-- Produces CALL-0001, CALL-0002, ...
CREATE SEQUENCE IF NOT EXISTS call_number_seq;

CREATE TABLE IF NOT EXISTS calls (
    call_id             TEXT PRIMARY KEY
                            DEFAULT ('CALL-' || lpad(nextval('call_number_seq')::text, 4, '0')),
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at            TIMESTAMPTZ,
    customer_intent     TEXT,
    order_id            TEXT REFERENCES orders (order_id),
    customer_verified   BOOLEAN NOT NULL DEFAULT FALSE,
    resolution_status   TEXT,
    tools_used          JSONB   NOT NULL DEFAULT '[]'::jsonb,
    handed_off_to_human BOOLEAN NOT NULL DEFAULT FALSE,
    language            TEXT,
    customer_sentiment  TEXT,
    voice_settings      JSONB   NOT NULL DEFAULT '{}'::jsonb,
    call_summary        TEXT,
    -- list of {role, text, timestamp, response_ms}
    transcript          JSONB   NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS calls_started_at_idx ON calls (started_at DESC);

CREATE TABLE IF NOT EXISTS handoffs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    call_id       TEXT NOT NULL REFERENCES calls (call_id),
    customer_name TEXT,
    order_id      TEXT REFERENCES orders (order_id),
    reason        TEXT NOT NULL,
    summary       TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Databases created before verification was recorded get the column here.
ALTER TABLE handoffs ADD COLUMN IF NOT EXISTS customer_verified BOOLEAN NOT NULL DEFAULT FALSE;
