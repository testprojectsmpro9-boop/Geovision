-- Safe initialization for the legacy GeoVision property demo in house_detection.
-- Creates only the required tables if missing and adds the contact columns
-- without deleting or renaming existing data.

CREATE TABLE IF NOT EXISTS camera_frames (
    frame_id SERIAL PRIMARY KEY,
    image_name VARCHAR(255),
    image_path TEXT,
    capture_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    altitude DOUBLE PRECISION,
    processed BOOLEAN DEFAULT FALSE
);

ALTER TABLE IF EXISTS camera_frames
    ADD COLUMN IF NOT EXISTS image_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS image_path TEXT,
    ADD COLUMN IF NOT EXISTS capture_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS altitude DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS processed BOOLEAN DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS properties (
    property_id SERIAL PRIMARY KEY,
    property_name VARCHAR(255),
    owner_name VARCHAR(255),
    email VARCHAR(255),
    phone_number VARCHAR(50),
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION
);

ALTER TABLE IF EXISTS properties
    ADD COLUMN IF NOT EXISTS owner_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS phone_number VARCHAR(50),
    ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;

CREATE TABLE IF NOT EXISTS detections (
    detection_id SERIAL PRIMARY KEY,
    frame_id INTEGER,
    property_id INTEGER,
    status VARCHAR(50),
    confidence DOUBLE PRECISION
);

ALTER TABLE IF EXISTS detections
    ADD COLUMN IF NOT EXISTS frame_id INTEGER,
    ADD COLUMN IF NOT EXISTS property_id INTEGER,
    ADD COLUMN IF NOT EXISTS status VARCHAR(50),
    ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION;
