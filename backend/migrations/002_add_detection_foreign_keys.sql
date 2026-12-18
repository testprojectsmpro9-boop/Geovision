-- Link detections to camera_frames and properties in house_detection.
-- Idempotent: each constraint is added only if it does not already exist.
-- Default ON DELETE NO ACTION -- nothing is cascaded or removed.
-- Run only after confirming there are no orphaned detections, otherwise
-- the ALTER fails and nothing changes.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'detections_frame_id_fkey'
          AND conrelid = 'detections'::regclass
    ) THEN
        ALTER TABLE detections
            ADD CONSTRAINT detections_frame_id_fkey
            FOREIGN KEY (frame_id) REFERENCES camera_frames (frame_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'detections_property_id_fkey'
          AND conrelid = 'detections'::regclass
    ) THEN
        ALTER TABLE detections
            ADD CONSTRAINT detections_property_id_fkey
            FOREIGN KEY (property_id) REFERENCES properties (property_id);
    END IF;
END $$;
