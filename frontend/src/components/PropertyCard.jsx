import {
    Alert,
    Card,
    CardContent,
    Chip,
    Divider,
    Typography,
} from "@mui/material";
import { NOT_SEGREGATED, SEGREGATED, displayStatus } from "../api";

function Field({ label, value }) {
    return (
        <Typography variant="body2" sx={{ py: 0.25 }}>
            <strong>{label}:</strong> {value}
        </Typography>
    );
}

/**
 * Latest recorded house/property, shaped exactly like one GET /frames record.
 * Shows only what the backend returns -- no address, no confidence.
 *
 * Read-only. This is the newest record, which changes on every poll and is
 * unrelated to the house the operator selected, so it offers no action.
 * Reporting is done on SelectedHouseCard.
 */
function PropertyCard({
    property,
    loading = false,
    error = null,
}) {
    if (!property) {
        return (
            <Card sx={{ mb: 2, borderRadius: 3 }}>
                <CardContent>
                    <Typography variant="h6">Current Property</Typography>
                    {error ? (
                        <Alert severity="error" sx={{ mt: 1 }}>
                            Property data unavailable: {error}
                        </Alert>
                    ) : (
                        <Typography variant="body2" color="text.secondary">
                            {loading ? "Loading..." : "Waiting for detection..."}
                        </Typography>
                    )}
                </CardContent>
            </Card>
        );
    }

    const status = displayStatus(property.segregation_status);
    const chipColor =
        status === NOT_SEGREGATED
            ? "error"
            : status === SEGREGATED
                ? "success"
                : "default";

    return (
        <Card sx={{ mb: 2, borderRadius: 3, boxShadow: 4 }}>
            <CardContent>

                <Typography variant="h6" gutterBottom>
                    Latest Recorded Property
                </Typography>

                <Divider sx={{ mb: 1.5 }} />

                <Field
                    label="Property / House"
                    value={property.property_label ?? "Unmatched"}
                />
                <Field label="Frame ID" value={property.frame_id} />
                <Field
                    label="Owner"
                    value={property.owner_name ?? "Not Available"}
                />
                <Field
                    label="Phone"
                    value={property.phone_number ?? "Not Available"}
                />
                <Field
                    label="Email"
                    value={property.email ?? "Not Available"}
                />
                <Field label="Latitude" value={property.latitude ?? "N/A"} />
                <Field label="Longitude" value={property.longitude ?? "N/A"} />
                <Field
                    label="Capture Time"
                    value={property.capture_time ?? "N/A"}
                />

                <Typography variant="body2" component="div" sx={{ py: 0.5 }}>
                    <strong>Status:</strong>{" "}
                    <Chip
                        label={status}
                        color={chipColor}
                        size="small"
                    />
                </Typography>

                <Typography
                    variant="caption"
                    color="text.secondary"
                    component="div"
                    sx={{ mt: 1 }}
                >
                    Read-only. Select a detected house to report it.
                </Typography>

                {error && (
                    <Typography
                        variant="caption"
                        color="error"
                        component="div"
                        sx={{ mt: 1 }}
                    >
                        Refresh failed: {error}
                    </Typography>
                )}

            </CardContent>
        </Card>
    );
}

export default PropertyCard;
