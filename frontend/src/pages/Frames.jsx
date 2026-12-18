import { useEffect, useState } from "react";
import { Alert } from "@mui/material";
import FramesTable from "../components/FramesTable";
import { getJSON } from "../api";

function Frames() {

    const [frames, setFrames] = useState([]);
    const [loadError, setLoadError] = useState(null);

    useEffect(() => {

        const fetchFrames = async () => {

            try {

                const data = await getJSON("/frames");
                setFrames(data);
                setLoadError(null);

            } catch (err) {

                console.error(err);
                setLoadError(err.message);

            }

        };

        fetchFrames();

    }, []);

    // Applied only after the backend confirmed the update.
    const handleStatusChange = (frameId, status) => {
        setFrames((prev) =>
            prev.map((frame) =>
                frame.frame_id === frameId
                    ? { ...frame, segregation_status: status }
                    : frame
            )
        );
    };

    return (

        <div style={{ padding: "30px" }}>

            <h2>Captured Frames</h2>

            {loadError && (
                <Alert severity="error" sx={{ mb: 2 }}>
                    Could not load frames: {loadError}
                </Alert>
            )}

            <FramesTable
                frames={frames}
                onStatusChange={handleStatusChange}
            />
        </div>

    );

}

export default Frames;
