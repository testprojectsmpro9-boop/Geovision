import { DataGrid } from "@mui/x-data-grid";
import { Alert, Button, Chip, Typography } from "@mui/material";
import { useState } from "react";
import ImageViewer from "./ImageViewer";
import {
    NOT_SEGREGATED,
    SEGREGATED,
    displayStatus,
    frameImageUrl,
    markNotSegregated as postNotSegregated,
} from "../api";

const orNotAvailable = (value) => value ?? "Not Available";

function FramesTable({ frames, onStatusChange }) {
    const [selectedFrameId, setSelectedFrameId] = useState(null);
    const [viewerOpen, setViewerOpen] = useState(false);
    const [updatingIds, setUpdatingIds] = useState(() => new Set());
    const [actionError, setActionError] = useState(null);

    const markNotSegregated = async (row) => {
        if (row.property_id == null || updatingIds.has(row.frame_id)) return;

        setActionError(null);
        setUpdatingIds((prev) => new Set(prev).add(row.frame_id));

        try {
            const { status } = await postNotSegregated(row);
            onStatusChange?.(row.frame_id, status);
        } catch (err) {
            setActionError(`Frame ${row.frame_id}: ${err.message}`);
        } finally {
            setUpdatingIds((prev) => {
                const next = new Set(prev);
                next.delete(row.frame_id);
                return next;
            });
        }
    };

    const columns = [
        {
            field: "frame_id",
            headerName: "ID",
            width: 70,
        },
        {
    field: "preview",
    headerName: "Preview",
    width: 120,
    sortable: false,
    renderCell: (params) => {

        const url = frameImageUrl(params.row);
        if (!url) return null;

        return (
            <div
                style={{
                    width: 80,
                    height: 60,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    overflow: "hidden",
                    borderRadius: 6,
                    border: "1px solid #ccc",
                }}
            >
                <img
                    src={url}
                    alt={params.row.image_name}
                    style={{
                        width: "100%",
                        height: "100%",
                        objectFit: "cover",
                        display: "block",
                        cursor: "pointer",
                    }}
                    onClick={() => {
                        setSelectedFrameId(params.row.frame_id);
                        setViewerOpen(true);
                    }}
                />
            </div>
        );
    },
},

        {
            field: "property_label",
            headerName: "Property / House",
            minWidth: 140,
            flex: 1,
            valueFormatter: (value) => value ?? "Unmatched",
        },
        {
            field: "owner_name",
            headerName: "Owner Name",
            minWidth: 140,
            flex: 1,
            valueFormatter: orNotAvailable,
        },
        {
            field: "phone_number",
            headerName: "Phone",
            width: 130,
            valueFormatter: orNotAvailable,
        },
        {
            field: "email",
            headerName: "Email",
            minWidth: 170,
            flex: 1,
            valueFormatter: orNotAvailable,
        },
        {
            field: "capture_time",
            headerName: "Capture Time",
            minWidth: 170,
            flex: 1,
        },
        {
            field: "latitude",
            headerName: "Latitude",
            width: 110,
        },
        {
            field: "longitude",
            headerName: "Longitude",
            width: 110,
        },
        {
    field: "segregation_status",
    headerName: "Status",
    width: 150,
    renderCell: (params) => (
        <Chip
            label={displayStatus(params.value)}
            color={
                params.value === NOT_SEGREGATED
                    ? "error"
                    : params.value === SEGREGATED
                        ? "success"
                        : "default"
            }
            size="small"
        />
    ),
},
        {
            field: "action",
            headerName: "Action",
            width: 160,
            sortable: false,
            filterable: false,
            renderCell: (params) => {
                const row = params.row;

                if (row.property_id == null) {
                    return (
                        <Typography variant="caption" color="text.secondary">
                            No property
                        </Typography>
                    );
                }

                if (row.segregation_status === NOT_SEGREGATED) {
                    return null;
                }

                const updating = updatingIds.has(row.frame_id);

                return (
                    <Button
                        variant="outlined"
                        color="error"
                        size="small"
                        disabled={updating}
                        onClick={(event) => {
                            event.stopPropagation();
                            markNotSegregated(row);
                        }}
                    >
                        {updating ? "Updating..." : NOT_SEGREGATED}
                    </Button>
                );
            },
        },
    ];

    const selectedRow =
        frames.find((frame) => frame.frame_id === selectedFrameId) || null;

    return (
    <>
        {actionError && (
            <Alert
                severity="error"
                sx={{ mb: 2 }}
                onClose={() => setActionError(null)}
            >
                Could not mark as Not Segregated. {actionError}
            </Alert>
        )}

        <div style={{ height: 700, width: "100%" }}>
            <DataGrid
                rows={frames}
                columns={columns}
                rowHeight={70}
                getRowId={(row) => row.frame_id}
                pageSizeOptions={[10, 25, 50]}
                initialState={{
                    pagination: {
                        paginationModel: {
                            pageSize: 10,
                        },
                    },
                }}
            />
        </div>

        <ImageViewer
    open={viewerOpen}
    frame={
        selectedRow && {
            image: frameImageUrl(selectedRow),
            data: selectedRow,
        }
    }
    onClose={() => setViewerOpen(false)}
/>
    </>
);
}
export default FramesTable;
