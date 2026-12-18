import { NOT_SEGREGATED, SEGREGATED, houseKey } from "../api";

/**
 * Every house detected in the live view, as a selectable list.
 *
 * Boxes can overlap (one house partly in front of another), which makes a
 * click on the preview ambiguous; this list selects any of them directly.
 */
function LiveHousesList({ houses = [], selectedKey, onSelect }) {
    if (houses.length === 0) return null;

    return (
        <div
            style={{
                background: "#ffffff",
                borderRadius: "12px",
                padding: "12px 16px",
                color: "#111827",
                marginBottom: "16px",
            }}
        >
            <h3 style={{ margin: "0 0 8px" }}>Detected Houses ({houses.length})</h3>

            {houses.map((house) => {
                const key = houseKey(house.class_name);
                const selected = key === selectedKey;
                const status = house.segregation_status;
                const flagged = status === NOT_SEGREGATED;
                // Only an explicit "Segregated" is green; "Not Assessed" is
                // neutral, like an unrecorded house.
                const neutral = status == null || (!flagged && status !== SEGREGATED);

                return (
                    <button
                        key={key}
                        type="button"
                        data-list-house-key={key}
                        aria-pressed={selected}
                        onClick={() => onSelect?.(house)}
                        style={{
                            display: "flex",
                            width: "100%",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: "8px",
                            padding: "6px 8px",
                            marginBottom: "4px",
                            border: selected ? "2px solid #facc15" : "1px solid #e5e7eb",
                            borderRadius: "8px",
                            background: selected ? "#fefce8" : "#ffffff",
                            cursor: "pointer",
                            fontSize: "13px",
                            textAlign: "left",
                        }}
                    >
                        <span style={{ fontWeight: 700 }}>
                            {house.property_label ?? house.class_name}
                        </span>
                        <span
                            style={{
                                fontSize: "11px",
                                fontWeight: 700,
                                padding: "2px 8px",
                                borderRadius: "999px",
                                background: neutral ? "#f3f4f6" : flagged ? "#fee2e2" : "#dcfce7",
                                color: neutral ? "#6b7280" : flagged ? "#b91c1c" : "#166534",
                            }}
                        >
                            {status ?? "Not recorded"}
                        </span>
                    </button>
                );
            })}
        </div>
    );
}

export default LiveHousesList;
