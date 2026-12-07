CREATE TABLE IF NOT EXISTS room_notifications (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    room_id INTEGER REFERENCES rooms(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('room_pending', 'room_approved')),
    room_title TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS room_notifications_recipient_idx
    ON room_notifications (recipient_id, id DESC);

CREATE OR REPLACE FUNCTION tronhanh_notify_room_status()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.status IS NOT DISTINCT FROM OLD.status THEN
            RETURN NEW;
        END IF;
        IF NEW.status = 'da_duyet' AND OLD.status = 'cho_duyet' THEN
            INSERT INTO room_notifications (recipient_id, room_id, kind, room_title)
            SELECT id, NEW.id, 'room_approved', NEW.title FROM users WHERE id = NEW.user_id;
        END IF;
    END IF;

    IF NEW.status = 'cho_duyet' THEN
        INSERT INTO room_notifications (recipient_id, room_id, kind, room_title)
        SELECT id, NEW.id, 'room_pending', NEW.title
        FROM users WHERE role = 'quan_tri' AND is_active = TRUE;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tronhanh_room_notifications ON rooms;
CREATE TRIGGER tronhanh_room_notifications
AFTER INSERT OR UPDATE OF status ON rooms
FOR EACH ROW EXECUTE FUNCTION tronhanh_notify_room_status();

INSERT INTO room_notifications (recipient_id, room_id, kind, room_title)
SELECT u.id, r.id, 'room_pending', r.title
FROM rooms AS r CROSS JOIN users AS u
WHERE r.status = 'cho_duyet' AND u.role = 'quan_tri' AND u.is_active = TRUE
  AND NOT EXISTS (
      SELECT 1 FROM room_notifications AS n
      WHERE n.recipient_id = u.id AND n.room_id = r.id AND n.kind = 'room_pending'
  );
