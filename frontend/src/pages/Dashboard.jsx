import { useState } from "react";
import PropertyCard from "../components/PropertyCard";
import { useEffect } from "react";
import Header from "../components/Header";

import CameraPreview from "../components/CameraPreview";
import StatusCards from "../components/StatusCards";
import ControlPanel from "../components/ControlPanel";

function Dashboard() {
    // ==============================
    // Dashboard State
    // ==============================

    const [cameraConnected, setCameraConnected] = useState(false);

    const [streaming, setStreaming] = useState(false);

    const [recorderStatus, setRecorderStatus] = useState("Idle");

    const [gpsConnected, setGpsConnected] = useState(false);

    const [databaseConnected, setDatabaseConnected] = useState(false);

    const [fps, setFps] = useState(0);

    const [resolution, setResolution] = useState("640 × 480");

    const [recording, setRecording] = useState(false);

    const [duration, setDuration] = useState("00:00:00");

    const [frames, setFrames] = useState(0);

    const [savedFile, setSavedFile] = useState("No recording saved yet");
    const [property, setProperty] = useState(null);

    const [previewMessage, setPreviewMessage] = useState(
        "Camera is currently inactive"
    );
    useEffect(() => {
    if (!streaming) return;

    const fetchStats = async () => {
        try {
            const response = await fetch("http://127.0.0.1:8000/stats");
            const data = await response.json();
            console.log("Latest detection:", data);
            

            setFps(data.fps);
            setResolution(data.resolution);
            setRecording(data.recording);
            setDuration(data.duration);
            setFrames(data.frames);
        } catch (err) {
            console.error(err);
        }
    };

    fetchStats();

    const interval = setInterval(fetchStats, 1000);

    return () => clearInterval(interval);
}, [streaming]);
useEffect(() => {

    if (!streaming) return;

    const fetchLatestDetection = async () => {

        try {

            const response = await fetch(
                "http://127.0.0.1:8000/latest_detection"
            );

            const data = await response.json();

            setProperty(data);

        } catch (err) {

            console.error(err);

        }

    };

    fetchLatestDetection();

    const interval = setInterval(fetchLatestDetection, 1000);

    return () => clearInterval(interval);

}, [streaming]);

   

    // ==============================
    // Temporary Button Functions
    // (Replace with backend API calls later)
    // ==============================

   const handleConnect = async () => {
    console.log("1. Button clicked");

    try {
        console.log("2. Sending request");

        const response = await fetch("http://127.0.0.1:8000/connect", {
            method: "POST",
        });

        console.log("3. Response received");
        console.log(response);

        const data = await response.json();

        console.log("4. JSON parsed");
        console.log(data);

        if (!response.ok) {
            throw new Error("Connection failed");
        }

        console.log("5. Updating React state");

        setCameraConnected(true);
        setPreviewMessage("Camera Connected");

        console.log("6. Finished");

    } catch (err) {
        console.error("CONNECT ERROR:", err);
        alert("Failed to connect camera");
    }
};

    const handleStartStreaming = async () => {
  try {
    const response = await fetch("http://127.0.0.1:8000/start", {
      method: "POST",
    });

    if (!response.ok) {
      throw new Error("Failed to start streaming");
    }

    const data = await response.json();
    console.log(data);

    setRecording(true);
    setStreaming(true);
    setPreviewMessage("Streaming...");

  } catch (err) {
    console.error(err);
    alert("Failed to start streaming");
  }
};

    const handleStopStreaming = async () => {
  try {
    const response = await fetch("http://127.0.0.1:8000/stop", {
      method: "POST",
    });

    if (!response.ok) throw new Error("Failed to stop");

    await response.json();

    setRecording(false);
    setStreaming(false);
    setPreviewMessage("Camera Stopped");

  } catch (err) {
    console.error(err);
  }
};

    const handleNotSegregated = async () => {

    console.log("CURRENT PROPERTY:", property);

    if (!property) {
        alert("No detection available");
        return;
    }

    const frameId = property.frame_id;
    const propertyId = property.property?.property_id;

    console.log("Frame ID:", frameId);
    console.log("Property ID:", propertyId);

    if (!frameId || !propertyId) {
        alert("Frame or property ID is missing");
        return;
    }

    try {

        const response = await fetch(
            `http://127.0.0.1:8000/detection/not-segregated?frame_id=${frameId}&property_id=${propertyId}`,
            {
                method: "POST"
            }
        );

        const data = await response.json();

        console.log("UPDATE RESPONSE:", data);

        if (!response.ok) {
            throw new Error(data.detail || "Failed to update status");
        }

        setProperty(prev => ({
            ...prev,
            status: "Not Segregated"
        }));

    } catch (err) {

        console.error("NOT SEGREGATED ERROR:", err);
        alert(err.message);

    }
};
    // ==============================
    // UI
    // ==============================
    return (
        <div className="dashboard">

            <Header />

            <div className="content">

    <div
        style={{
            display: "flex",
            flex: 1,
            gap: "20px",
            alignItems: "stretch",
            minWidth: 0
        }}
    >

        {/* ==============================
            LEFT — NEARBY PROPERTIES
        ============================== */}

        <div
            style={{
                flex: "1 1 260px",
                minWidth: "240px",
                maxHeight: "600px",
                overflowY: "auto",
                background: "#ffffff",
                borderRadius: "12px",
                padding: "18px",
                color: "#111827",
                boxSizing: "border-box"
            }}
        >

            <h2
                style={{
                    marginTop: 0,
                    marginBottom: "8px",
                    color: "#111827"
                }}
            >
                Nearby Properties
            </h2>

            <p
                style={{
                    marginTop: 0,
                    color: "#4b5563",
                    fontSize: "14px"
                }}
            >
                GPS search radius:{" "}
                {property?.search_radius ?? 50} m
            </p>

            {property?.candidates?.length > 0 ? (

                property.candidates.map((candidate) => (

                    <div
                        key={candidate.property_id}
                        style={{
                            padding: "14px",
                            marginBottom: "10px",
                            borderRadius: "8px",
                            background: "#f5f5f5",
                            border: "1px solid #e5e5e5",
                            color: "#111827"
                        }}
                    >

                        <div
                            style={{
                                display: "flex",
                                justifyContent: "space-between",
                                alignItems: "center"
                            }}
                        >

                            <strong
                                style={{
                                    color: "#111827"
                                }}
                            >
                                {candidate.property_name}
                            </strong>

                            <strong
                                style={{
                                    color: "#111827"
                                }}
                            >
                                {candidate.distance} m
                            </strong>

                        </div>

                        <div
                            style={{
                                marginTop: "6px",
                                fontSize: "13px",
                                color: "#6b7280"
                            }}
                        >
                            Property ID: {candidate.property_id}
                        </div>

                    </div>

                ))

            ) : (

                <div
                    style={{
                        padding: "15px",
                        borderRadius: "8px",
                        background: "#f5f5f5",
                        color: "#6b7280"
                    }}
                >
                    No nearby properties detected.
                </div>

            )}

        </div>


        {/* ==============================
            CENTER — CAMERA
        ============================== */}

        <div
            style={{
                flex: "3 1 600px",
                minWidth: 0
            }}
        >

            <CameraPreview
                previewMessage={previewMessage}
                recording={recording}
            />

        </div>


        {/* ==============================
            RIGHT — CURRENT PROPERTY
        ============================== */}

        <div
            style={{
                flex: "1 1 280px",
                minWidth: "260px"
            }}
        >

            <PropertyCard property={property} />

        </div>

    </div>

</div>

                   

            {/* Status */}
            <StatusCards
                fps={fps}
                resolution={resolution}
                recording={recording}
                duration={duration}
                frames={frames}
            />

            {/* Controls */}
            <ControlPanel
                cameraConnected={cameraConnected}
                recording={recording}
                onConnect={handleConnect}
                onStart={handleStartStreaming}
                onStop={handleStopStreaming}
                onCapture={handleNotSegregated}
            />

        </div>
    );
}

export default Dashboard;