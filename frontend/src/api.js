// Single place the frontend learns where the backend is.
//
// Hardcoding 127.0.0.1 meant a phone could never reach the backend, and the
// phone is the preferred location source. The default below resolves to
// whatever host served the page, so opening the dashboard from a phone at
// http://<laptop-ip>:5173 talks to http://<laptop-ip>:8000 automatically.
//
// Override explicitly with a VITE_API_BASE entry in frontend/.env.local.

const explicit = import.meta.env?.VITE_API_BASE;

export const API_BASE =
    explicit && explicit.trim() !== ""
        ? explicit.trim().replace(/\/$/, "")
        : `${window.location.protocol}//${window.location.hostname}:8000`;

export async function getJSON(path) {
    const response = await fetch(`${API_BASE}${path}`);
    if (!response.ok) {
        throw new Error(`GET ${path} failed: ${response.status}`);
    }
    return response.json();
}

export async function postJSON(path, body) {
    const response = await fetch(`${API_BASE}${path}`, {
        method: "POST",
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || `POST ${path} failed: ${response.status}`);
    }
    return data;
}

export const NOT_SEGREGATED = "Not Segregated";

export const SEGREGATED = "Segregated";

// A recorded detection nobody has reported on (status NULL in the database).
// It is not evidence of segregation, so it is never shown as "Segregated".
export const NOT_ASSESSED = "Not Assessed";

// Display value of a persisted status: the stored value as-is, or
// NOT_ASSESSED when nothing was stored.
export const displayStatus = (status) => status || NOT_ASSESSED;

// Browser URL for a /frames record's image, served from the backend's
// /captured_frames static mount. null when the record has no image.
export function frameImageUrl(row) {
    if (!row?.image_path) return null;
    return `${API_BASE}/${row.image_path.replace(/\\/g, "/")}`;
}

// Flags exactly one detection as Not Segregated; only its status changes.
// `target` is a /frames record or a selected live house. With a
// detection_id the update is exact (one frame may show several houses);
// otherwise the original frame_id + property_id pair is used. Resolves to
// the confirmed { status, detection_id, frame_id, property_id }; throws
// unless the backend confirmed the update.
export async function markNotSegregated(target) {
    const params = new URLSearchParams(
        target.detection_id != null
            ? { detection_id: target.detection_id }
            : { frame_id: target.frame_id, property_id: target.property_id }
    );
    const result = await postJSON(`/detection/not-segregated?${params}`);
    if (!result.success) {
        throw new Error("Backend did not confirm the update");
    }
    return {
        status: result.status || NOT_SEGREGATED,
        detection_id: result.detection_id ?? target.detection_id ?? null,
        frame_id: result.frame_id,
        property_id: result.property_id,
    };
}

// Same class, same live sighting -> same key. Used to keep one detected
// house selected across detection refreshes.
export const houseKey = (className) => (className || "").trim().toLowerCase();
