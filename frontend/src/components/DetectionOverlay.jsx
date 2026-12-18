import { useEffect, useRef, useState } from "react";
import { NOT_SEGREGATED, SEGREGATED, houseKey } from "../api";

const COLORS = {
    segregated: "#22c55e",
    notSegregated: "#ef4444",
    notAssessed: "#60a5fa",
    unrecorded: "#9ca3af",
    selected: "#facc15",
};

/**
 * Clickable boxes over the live preview, one per detected house.
 *
 * `detections` are the live boxes from /demo/stats, each already merged with
 * its persisted status (`segregation_status`, null while unrecorded).
 * `frameSize` is [width, height] of the frame the bbox pixels refer to; the
 * preview <img> is drawn with object-fit: contain, so the same letterboxing
 * is applied here.
 */
function DetectionOverlay({ detections = [], frameSize, selectedKey, onSelect }) {
    const ref = useRef(null);
    const [box, setBox] = useState({ width: 0, height: 0 });

    useEffect(() => {
        const element = ref.current;
        if (!element) return undefined;
        const observer = new ResizeObserver(([entry]) => {
            const { width, height } = entry.contentRect;
            setBox({ width, height });
        });
        observer.observe(element);
        return () => observer.disconnect();
    }, []);

    const [frameW, frameH] = frameSize || [0, 0];
    const ready = frameW > 0 && frameH > 0 && box.width > 0 && box.height > 0;
    const scale = ready ? Math.min(box.width / frameW, box.height / frameH) : 0;
    const offsetX = ready ? (box.width - frameW * scale) / 2 : 0;
    const offsetY = ready ? (box.height - frameH * scale) / 2 : 0;

    // Largest first: a house whose box lies inside another's is drawn on
    // top and stays clickable instead of being covered.
    const area = ([x1, y1, x2, y2]) => Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
    const ordered = [...detections].sort((a, b) => area(b.bbox) - area(a.bbox));

    return (
        <div
            ref={ref}
            data-testid="detection-overlay"
            style={{ position: "absolute", inset: 0, pointerEvents: "none" }}
        >
            {ready &&
                ordered.map((detection) => {
                    const key = houseKey(detection.class_name);
                    const [x1, y1, x2, y2] = detection.bbox;
                    const selected = key === selectedKey;
                    const status = detection.segregation_status;
                    const color = selected
                        ? COLORS.selected
                        : status == null
                            ? COLORS.unrecorded
                            : status === NOT_SEGREGATED
                                ? COLORS.notSegregated
                                : status === SEGREGATED
                                    ? COLORS.segregated
                                    : COLORS.notAssessed;
                    const label = `${detection.property_label ?? detection.class_name} · ${
                        status ?? "not recorded"
                    }`;

                    return (
                        <button
                            key={`${key}-${x1}-${y1}`}
                            type="button"
                            data-house-key={key}
                            data-detection-id={detection.detection_id ?? ""}
                            aria-pressed={selected}
                            aria-label={`Select ${label}`}
                            title={label}
                            onClick={() => onSelect?.(detection)}
                            style={{
                                position: "absolute",
                                left: offsetX + x1 * scale,
                                top: offsetY + y1 * scale,
                                width: Math.max(4, (x2 - x1) * scale),
                                height: Math.max(4, (y2 - y1) * scale),
                                border: `${selected ? 4 : 2}px solid ${color}`,
                                background: selected ? "rgba(250, 204, 21, 0.12)" : "transparent",
                                borderRadius: 4,
                                padding: 0,
                                cursor: "pointer",
                                pointerEvents: "auto",
                            }}
                        >
                            <span
                                style={{
                                    position: "absolute",
                                    left: -2,
                                    // Inside the box when it touches the top edge.
                                    top: offsetY + y1 * scale < 22 ? 2 : -22,
                                    whiteSpace: "nowrap",
                                    background: color,
                                    color: "#111827",
                                    fontSize: 11,
                                    fontWeight: 700,
                                    padding: "2px 6px",
                                    borderRadius: 4,
                                }}
                            >
                                {label}
                            </span>
                        </button>
                    );
                })}
        </div>
    );
}

export default DetectionOverlay;
