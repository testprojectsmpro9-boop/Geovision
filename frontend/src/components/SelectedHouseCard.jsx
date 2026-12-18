import {
    Alert,
    Button,
    Card,
    CardContent,
    Chip,
    Divider,
    Typography,
} from "@mui/material";
import { NOT_SEGREGATED, SEGREGATED } from "../api";

// Shown for a field the record does not have; never a guessed value.
const NOT_AVAILABLE = "Not Available";

function Field({ label, value }) {
    return (
        <Typography variant="body2" sx={{ py: 0.25 }}>
            <strong>{label}:</strong> {value}
        </Typography>
    );
}

/**
 * The detected house the operator selected on the live preview.
 *
 * Not Segregated is offered only for a house that has a persisted detection
 * linked to a real property. Everything else says why not, instead of
 * pretending a property exists.
 */
function SelectedHouseCard({
    house,
    inView,
    updating = false,
    error = null,
    onMarkNotSegregated,
    onClear,
}) {
    if (!house) return null;

    const recorded = house.detection_id != null;
    const matched = house.property_id != null;
    const status = house.segregation_status;
    const flagged = status === NOT_SEGREGATED;
    const canFlag = recorded && matched && !flagged;

    let reason = null;
    if (!recorded) {
        reason =
            "Not recorded yet: only property detections at sufficient confidence, " +
            "seen on consecutive frames, become records.";
    } else if (!matched) {
        reason =
            "Unmatched: no property master record for this class, so there is no " +
            "property ID to record a status against.";
    }

    return (
        <Card sx={{ mb: 2, borderRadius: 3, boxShadow: 4, border: "2px solid #facc15" }}>
            <CardContent>
                <Typography variant="h6" gutterBottom>
                    Selected House{inView ? "" : " (out of view)"}
                </Typography>

                <Divider sx={{ mb: 1.5 }} />

                <Field
                    label="Property / House"
                    value={house.property_label ?? "Unmatched"}
                />
                <Field label="Detected class" value={house.class_name} />
                <Field label="Property ID" value={house.property_id ?? "None"} />
                <Field
                    label="Confidence"
                    value={`${(Number(house.confidence) * 100).toFixed(1)}%`}
                />
                <Field label="Detection ID" value={house.detection_id ?? "Not recorded"} />
                <Field label="Frame ID" value={house.frame_id ?? "Not recorded"} />
                <Field
                    label="Owner / Citizen"
                    value={house.owner_name ?? NOT_AVAILABLE}
                />
                <Field label="Latitude" value={house.latitude ?? NOT_AVAILABLE} />
                <Field label="Longitude" value={house.longitude ?? NOT_AVAILABLE} />

                <Typography variant="body2" component="div" sx={{ py: 0.5 }}>
                    <strong>Status:</strong>{" "}
                    {status ? (
                        <Chip
                            label={status}
                            color={
                                flagged
                                    ? "error"
                                    : status === SEGREGATED
                                        ? "success"
                                        : "default"
                            }
                            size="small"
                        />
                    ) : (
                        <Chip label="Not recorded" size="small" />
                    )}
                </Typography>

                {canFlag && (
                    <Button
                        variant="outlined"
                        color="error"
                        size="small"
                        fullWidth
                        sx={{ mt: 1 }}
                        disabled={updating}
                        onClick={onMarkNotSegregated}
                    >
                        {updating ? "Updating..." : NOT_SEGREGATED}
                    </Button>
                )}

                {reason && (
                    <Typography
                        variant="caption"
                        color="text.secondary"
                        component="div"
                        sx={{ mt: 1 }}
                    >
                        {reason}
                    </Typography>
                )}

                {error && (
                    <Alert severity="error" sx={{ mt: 1 }}>
                        {error}
                    </Alert>
                )}

                <Button size="small" sx={{ mt: 1 }} onClick={onClear}>
                    Clear selection
                </Button>
            </CardContent>
        </Card>
    );
}

export default SelectedHouseCard;
