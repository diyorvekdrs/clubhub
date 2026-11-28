-- ClubHub schema (PostgreSQL 16)
-- Run with:  flask --app wsgi init-db
-- WARNING: drops and recreates every table.

DROP TABLE IF EXISTS registrations, events, club_organisers, venues, categories, clubs, users CASCADE;

-- ---------------------------------------------------------------------------
-- users: everyone who logs in. Role decides what they may do.
-- ---------------------------------------------------------------------------
CREATE TABLE users (
    id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name          VARCHAR(100) NOT NULL CHECK (length(trim(name)) >= 2),
    email         VARCHAR(255) NOT NULL UNIQUE CHECK (email = lower(email) AND email LIKE '%_@_%'),
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL DEFAULT 'attendee'
                  CHECK (role IN ('admin', 'organiser', 'attendee')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- clubs: student clubs and societies that run events.
-- ---------------------------------------------------------------------------
CREATE TABLE clubs (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        VARCHAR(120) NOT NULL UNIQUE,
    description TEXT,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- club_organisers: many-to-many. A user can organise several clubs and a
-- club can have several organisers. Ownership checks use this table:
-- an organiser may only edit events of clubs they belong to.
-- ---------------------------------------------------------------------------
CREATE TABLE club_organisers (
    club_id  INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (club_id, user_id)
);

-- ---------------------------------------------------------------------------
-- categories: lookup table (Sport, Tech, Music...).
-- ---------------------------------------------------------------------------
CREATE TABLE categories (
    id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE
);

-- ---------------------------------------------------------------------------
-- venues: separate table so a room's address and capacity are stored once,
-- not repeated on every event held there (3NF).
-- ---------------------------------------------------------------------------
CREATE TABLE venues (
    id       INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name     VARCHAR(120) NOT NULL UNIQUE,
    address  VARCHAR(255),
    capacity INTEGER NOT NULL CHECK (capacity > 0)
);

-- ---------------------------------------------------------------------------
-- events
-- ---------------------------------------------------------------------------
CREATE TABLE events (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    club_id     INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    venue_id    INTEGER REFERENCES venues(id) ON DELETE SET NULL,     -- NULL = online / TBA
    created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    title       VARCHAR(150) NOT NULL CHECK (length(trim(title)) >= 3),
    description TEXT NOT NULL DEFAULT '',
    starts_at   TIMESTAMPTZ NOT NULL,
    ends_at     TIMESTAMPTZ NOT NULL,
    capacity    INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 5000),
    image_url   VARCHAR(500) CHECK (image_url IS NULL OR image_url LIKE 'https://%'),
    status      VARCHAR(20) NOT NULL DEFAULT 'published'
                CHECK (status IN ('draft', 'published', 'cancelled')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT events_end_after_start CHECK (ends_at > starts_at)
);

CREATE INDEX events_starts_at_idx ON events (starts_at);
CREATE INDEX events_club_idx      ON events (club_id);

-- ---------------------------------------------------------------------------
-- registrations: many-to-many between users and events, with its own data.
-- ticket_code is the random value encoded in the QR ticket. It is a UUID,
-- so it cannot be guessed from the registration id.
-- ---------------------------------------------------------------------------
CREATE TABLE registrations (
    id            INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_id      INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    status        VARCHAR(20) NOT NULL DEFAULT 'registered'
                  CHECK (status IN ('registered', 'cancelled')),
    ticket_code   UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    registered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    checked_in_at TIMESTAMPTZ,
    CONSTRAINT registrations_one_per_user UNIQUE (user_id, event_id),
    -- You can only be checked in if you are registered
    CONSTRAINT registrations_checkin_needs_registration
        CHECK (checked_in_at IS NULL OR status = 'registered')
);

CREATE INDEX registrations_event_idx ON registrations (event_id);

-- Keep events.updated_at current on every UPDATE
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER events_set_updated_at
    BEFORE UPDATE ON events
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
