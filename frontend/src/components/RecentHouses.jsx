import { useState } from "react";
import { NOT_SEGREGATED, SEGREGATED, displayStatus, frameImageUrl } from "../api";

const MAX_ROWS = 5;

function Thumbnail({ row }) {
    const [failed, setFailed] = useState(false);
    const url = frameImageUrl(row);

    const box = {
        width: "56px",
        height: "42px",
        flexShrink: 0,
        borderRadius: "6px",
        background: "#e5e7eb",
        overflow: "hidden",
    };

    if (!url || failed) return <div style={box} />;

    return (
        <div style={box}>
            <img
                src={url}
                alt=""
                onError={() => setFailed(true)}
                style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
            />
        </div>
    );
}

/**
 * The newest persisted house records from GET /frames (newest first).
 * Owner/contact stay on the Current Property card; this is a glance list.
 */
function RecentHouses({ houses = [], error = null }) {
    const recent = houses.slice(0, MAX_ROWS);

    return (
        <div
            style={{
                width: "100%",
                minWidth: 0,
                maxHeight: "600px",
                overflowY: "auto",
                background: "#ffffff",
                borderRadius: "12px",
                padding: "18px",
                color: "#111827",
                boxSizing: "border-box",
            }}
        >
            <div
                style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: "14px",
                }}
            >
                <h2 style={{ margin: 0, color: "#111827" }}>Recent Houses</h2>
                <span
                    style={{
                        background: "#111827",
                        color: "#ffffff",
                        padding: "5px 10px",
                        borderRadius: "20px",
                        fontSize: "13px",
                        fontWeight: "bold",
                    }}
                >
                    {houses.length}
                </span>
            </div>

            {error && recent.length === 0 ? (
                <div style={{ fontSize: "13px", color: "#b91c1c" }}>
                    House data unavailable: {error}
                </div>
            ) : recent.length === 0 ? (
                <div
                    style={{
                        padding: "14px",
                        background: "#f3f4f6",
                        borderRadius: "8px",
                        color: "#4b5563",
                    }}
                >
                    No houses recorded yet.
                </div>
            ) : (
                recent.map((row) => {
                    const status = displayStatus(row.segregation_status);
                    const flagged = status === NOT_SEGREGATED;
                    const segregated = status === SEGREGATED;

                    return (
                        <div
                            key={row.frame_id}
                            data-frame-id={row.frame_id}
                            style={{
                                display: "flex",
                                gap: "10px",
                                alignItems: "center",
                                padding: "10px 0",
                                borderBottom: "1px solid #e5e7eb",
                            }}
                        >
                            <Thumbnail row={row} />

                            <div style={{ minWidth: 0, flex: 1 }}>
                                <div
                                    style={{
                                        fontWeight: 700,
                                        fontSize: "14px",
                                        overflow: "hidden",
                                        textOverflow: "ellipsis",
                                        whiteSpace: "nowrap",
                                    }}
                                >
                                    {row.property_label ?? "Unmatched"}
                                </div>
                                <div style={{ fontSize: "12px", color: "#6b7280" }}>
                                    {row.capture_time}
                                </div>
                                <span
                                    style={{
                                        display: "inline-block",
                                        marginTop: "4px",
                                        padding: "2px 8px",
                                        borderRadius: "999px",
                                        fontSize: "11px",
                                        fontWeight: 700,
                                        background: flagged ? "#fee2e2" : segregated ? "#dcfce7" : "#f3f4f6",
                                        color: flagged ? "#b91c1c" : segregated ? "#166534" : "#6b7280",
                                    }}
                                >
                                    {status}
                                </span>
                            </div>
                        </div>
                    );
                })
            )}
        </div>
    );
}

export default RecentHouses;
