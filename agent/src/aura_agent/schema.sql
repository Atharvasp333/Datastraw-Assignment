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

-- The voices the control panel offers. The agent and the web app both read this table, so the catalogue
-- lives in one place. Each row names the same voice on both TTS providers (TTS_PROVIDER picks which is used).
-- Both are female voices that speak English and Hindi. Re-running this file refreshes the rows.
CREATE TABLE IF NOT EXISTS voices (
    key               TEXT PRIMARY KEY,
    label             TEXT     NOT NULL,
    description       TEXT     NOT NULL,
    cartesia_voice_id TEXT     NOT NULL,
    sarvam_speaker    TEXT     NOT NULL,
    sort_order        SMALLINT NOT NULL
);

INSERT INTO voices (key, label, description, cartesia_voice_id, sarvam_speaker, sort_order) VALUES
    -- BEGIN VOICES
    ('voice_a', 'Voice A', 'Female. English and Hindi. Sana on Cartesia, Ishita on Sarvam.', 'e6b71342-48f1-4c70-a13a-d197b176ff24', 'ishita_enhi_customer', 1),
    ('voice_b', 'Voice B', 'Female. English and Hindi. Jacqueline on Cartesia, Simran on Sarvam.', '9626c31c-bec5-4cca-baa8-f8ba9e84c8bc', 'simran_enhi_customer', 2)
    -- END VOICES
ON CONFLICT (key) DO UPDATE SET
    label             = EXCLUDED.label,
    description       = EXCLUDED.description,
    cartesia_voice_id = EXCLUDED.cartesia_voice_id,
    sarvam_speaker    = EXCLUDED.sarvam_speaker,
    sort_order        = EXCLUDED.sort_order;

-- Exactly one row: the id column can only ever be 1.
CREATE TABLE IF NOT EXISTS settings (
    id                  SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    speed               REAL NOT NULL DEFAULT 1.0 CHECK (speed BETWEEN 0.7 AND 1.3),
    tone                TEXT NOT NULL DEFAULT 'Friendly'
                            CHECK (tone IN ('Friendly', 'Formal', 'Empathetic')),
    voice               TEXT NOT NULL DEFAULT 'voice_a',
    language            TEXT NOT NULL DEFAULT 'Auto'
                            CHECK (language IN ('Auto', 'English', 'Hindi', 'Hinglish')),
    reply_length        TEXT NOT NULL DEFAULT 'Short' CHECK (reply_length IN ('Short', 'Detailed')),
    custom_instructions TEXT NOT NULL DEFAULT '',
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

-- Databases created before the control panel existed: the old default voice was 'default', and there was no
-- limit on the custom instructions. These statements are safe to run again.
ALTER TABLE settings ALTER COLUMN voice SET DEFAULT 'voice_a';
UPDATE settings SET voice = 'voice_a' WHERE voice NOT IN (SELECT key FROM voices);
ALTER TABLE settings DROP CONSTRAINT IF EXISTS settings_voice_fkey;
ALTER TABLE settings ADD CONSTRAINT settings_voice_fkey FOREIGN KEY (voice) REFERENCES voices (key);
ALTER TABLE settings DROP CONSTRAINT IF EXISTS settings_custom_instructions_length;
ALTER TABLE settings ADD CONSTRAINT settings_custom_instructions_length CHECK (char_length(custom_instructions) <= 500);

-- "Reset to default" in the panel. Every column goes back to its DEFAULT above, so the defaults live in one place.
CREATE OR REPLACE FUNCTION reset_settings() RETURNS void
LANGUAGE sql
AS $$
    UPDATE settings
    SET speed = DEFAULT, tone = DEFAULT, voice = DEFAULT, language = DEFAULT, reply_length = DEFAULT,
        custom_instructions = DEFAULT, updated_at = now()
    WHERE id = 1;
$$;

-- Voice previews, made once per provider and voice by the web app, then served from here.
CREATE TABLE IF NOT EXISTS voice_previews (
    voice_key    TEXT        NOT NULL REFERENCES voices (key) ON DELETE CASCADE,
    provider     TEXT        NOT NULL CHECK (provider IN ('cartesia', 'sarvam')),
    text_hash    TEXT        NOT NULL,
    content_type TEXT        NOT NULL,
    audio        BYTEA       NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (voice_key, provider, text_hash)
);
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
-- Call records (added later, so these are ALTERs: the live database keeps its rows).
-- room_name is how the caller's browser finds its own record after the call. analysis_status says whether the
-- model's labels are in yet: 'pending' (facts saved, labels not yet), 'done' (all labels from the model) or
-- 'fallback' (some or all labels come from the code because the model's answer was unusable).
ALTER TABLE calls ADD COLUMN IF NOT EXISTS room_name TEXT;
ALTER TABLE calls ADD COLUMN IF NOT EXISTS analysis_status TEXT NOT NULL DEFAULT 'pending';
CREATE INDEX IF NOT EXISTS calls_room_name_idx ON calls (room_name);
-- The manager marks a call as followed up from the dashboard or the call page. NULL means not followed up.
ALTER TABLE calls ADD COLUMN IF NOT EXISTS followed_up_at TIMESTAMPTZ;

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

-- The ONE place the six demo orders are defined. scripts/seed.py (psycopg) and the web
-- "Reset demo data" route (Neon driver) both just call: SELECT reset_demo_orders();
-- It inserts the orders, or puts them back exactly as they were (a cancelled order is
-- Processing again) with every date recomputed from now(). Calls, handoffs and settings
-- are not touched. Returns the number of orders written.
-- Keep one order per line: tests/test_seed_sql.py reads this block.
CREATE OR REPLACE FUNCTION reset_demo_orders() RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    -- 6 PM today, India time (what "Expected by 6 PM today" means)
    six_pm_ist timestamptz :=
        (date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') + interval '18 hours') AT TIME ZONE 'Asia/Kolkata';
    loaded integer;
BEGIN
    INSERT INTO orders (
        order_id, customer_name, phone_last4, item, value_inr, payment_method, status,
        carrier, tracking_id, ordered_at, expected_delivery_at, delivered_at, cancelled_at, notes, updated_at
    ) VALUES
        -- BEGIN DEMO ORDERS
        ('ORD-101', 'Priya Sharma', '4321', 'Vitamin C Serum (30ml)', 699, 'Prepaid', 'Out for Delivery', 'BlueDart', 'BD-982103', now() - interval '3 days', six_pm_ist, NULL, NULL, 'Expected by 6 PM today', now()),
        ('ORD-102', 'Rahul Verma', '8890', 'Hydrating Sunscreen SPF 50', 499, 'Prepaid', 'Delivered', 'Delhivery', 'DL-441029', now() - interval '19 days', NULL, now() - interval '14 days', NULL, NULL, now()),
        ('ORD-103', 'Ananya Patel', '1177', 'Green Tea Face Wash + Toner', 850, 'COD', 'Processing', NULL, NULL, now() - interval '3 hours', NULL, NULL, NULL, NULL, now()),
        ('ORD-104', 'Karan Mehta', '5602', 'Night Repair Cream', 1250, 'Prepaid', 'Delivered', 'BlueDart', 'BD-982377', now() - interval '7 days', NULL, now() - interval '3 days', NULL, NULL, now()),
        ('ORD-105', 'Sneha Iyer', '7345', 'Skincare Gift Box', 2799, 'Prepaid', 'Shipped', 'Delhivery', 'DL-441506', now() - interval '3 days', now() + interval '2 days', NULL, NULL, NULL, now()),
        ('ORD-106', 'Imran Khan', '2468', 'Rose Toner (glass bottle)', 450, 'COD', 'Delivered', 'BlueDart', 'BD-982410', now() - interval '5 days', NULL, now() - interval '1 days', NULL, NULL, now())
        -- END DEMO ORDERS
    ON CONFLICT (order_id) DO UPDATE SET
        customer_name        = EXCLUDED.customer_name,
        phone_last4          = EXCLUDED.phone_last4,
        item                 = EXCLUDED.item,
        value_inr            = EXCLUDED.value_inr,
        payment_method       = EXCLUDED.payment_method,
        status               = EXCLUDED.status,
        carrier              = EXCLUDED.carrier,
        tracking_id          = EXCLUDED.tracking_id,
        ordered_at           = EXCLUDED.ordered_at,
        expected_delivery_at = EXCLUDED.expected_delivery_at,
        delivered_at         = EXCLUDED.delivered_at,
        cancelled_at         = EXCLUDED.cancelled_at,
        notes                = EXCLUDED.notes,
        updated_at           = now();

    GET DIAGNOSTICS loaded = ROW_COUNT;
    RETURN loaded;
END;
$$;
-- A rate limit that works on Vercel: one counter per visitor (a hash of the address, never the address), route and
-- ten-minute window, shared by every server. The web app adds one to hits per request and drops windows older than a day.
CREATE TABLE IF NOT EXISTS rate_limits (
    bucket       TEXT        NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    hits         INTEGER     NOT NULL DEFAULT 0,
    PRIMARY KEY (bucket, window_start)
);
