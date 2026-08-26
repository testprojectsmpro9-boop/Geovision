import { useState, useEffect } from "react";

import Header from "../components/Header";
import CameraPreview from "../components/CameraPreview";
import StatusCards from "../components/StatusCards";
import ControlPanel from "../components/ControlPanel";


function Dashboard() {

    // ==========================================
    // CAMERA STATE
    // ==========================================

    const [cameraConnected, setCameraConnected] = useState(false);

    const [streaming, setStreaming] = useState(false);

    const [fps, setFps] = useState(0);

    const [resolution, setResolution] = useState("640 × 480");

    const [recording, setRecording] = useState(false);

    const [duration, setDuration] = useState("00:00:00");

    const [frames, setFrames] = useState(0);

    const [previewMessage, setPreviewMessage] = useState(
        "Camera is currently inactive"
    );


    // ==========================================
    // PEOPLE TRACKING STATE
    // ==========================================

    const [people, setPeople] = useState([]);


    // ==========================================
    // FETCH CAMERA STATS
    // ==========================================

    useEffect(() => {

        if (!streaming) return;


        const fetchStats = async () => {

            try {

                const response = await fetch(
                    "http://127.0.0.1:8000/stats"
                );

                const data = await response.json();


                setFps(data.fps);

                setResolution(data.resolution);

                setRecording(data.recording);

                setDuration(data.duration);

                setFrames(data.frames);

            }

            catch (err) {

                console.error(
                    "STATS ERROR:",
                    err
                );

            }

        };


        fetchStats();


        const interval = setInterval(
            fetchStats,
            1000
        );


        return () =>
            clearInterval(interval);

    }, [streaming]);


    // ==========================================
    // FETCH TRACKED PEOPLE
    // ==========================================

    useEffect(() => {

        if (!streaming) return;


        const fetchPeople = async () => {

            try {

                const response = await fetch(
                    "http://127.0.0.1:8000/people"
                );

                const data = await response.json();


                setPeople(
                    data.people || []
                );

            }

            catch (err) {

                console.error(
                    "PEOPLE ERROR:",
                    err
                );

            }

        };


        fetchPeople();


        const interval = setInterval(
            fetchPeople,
            500
        );


        return () =>
            clearInterval(interval);

    }, [streaming]);


    // ==========================================
    // CONNECT CAMERA
    // ==========================================

    const handleConnect = async () => {

        try {

            const response = await fetch(
                "http://127.0.0.1:8000/connect",
                {
                    method: "POST"
                }
            );


            if (!response.ok) {

                throw new Error(
                    "Connection failed"
                );

            }


            setCameraConnected(true);

            setPreviewMessage(
                "Camera Connected"
            );

        }

        catch (err) {

            console.error(
                "CONNECT ERROR:",
                err
            );

            alert(
                "Failed to connect camera"
            );

        }

    };


    // ==========================================
    // START STREAMING
    // ==========================================

    const handleStartStreaming = async () => {

        try {

            const response = await fetch(
                "http://127.0.0.1:8000/start",
                {
                    method: "POST"
                }
            );


            if (!response.ok) {

                throw new Error(
                    "Failed to start streaming"
                );

            }


            setRecording(true);

            setStreaming(true);

            setPreviewMessage(
                "Streaming..."
            );

        }

        catch (err) {

            console.error(err);

            alert(
                "Failed to start streaming"
            );

        }

    };


    // ==========================================
    // STOP STREAMING
    // ==========================================

    const handleStopStreaming = async () => {

        try {

            const response = await fetch(
                "http://127.0.0.1:8000/stop",
                {
                    method: "POST"
                }
            );


            if (!response.ok) {

                throw new Error(
                    "Failed to stop"
                );

            }


            await response.json();


            setRecording(false);

            setStreaming(false);

            setPeople([]);

            setPreviewMessage(
                "Camera Stopped"
            );

        }

        catch (err) {

            console.error(
                "STOP ERROR:",
                err
            );

        }

    };


    // ==========================================
    // UI
    // ==========================================

    return (

        <div className="dashboard">

            <Header />

            <div
                style={{
                    display: "flex",
                    justifyContent: "flex-end",
                    padding: "12px 24px 0"
                }}
            >
                <button
                    onClick={() => {
                        window.location.href = "/garbage-collectors";
                    }}
                    style={{
                        padding: "10px 16px",
                        border: "none",
                        borderRadius: "8px",
                        background: "#111827",
                        color: "#ffffff",
                        fontWeight: "600",
                        cursor: "pointer"
                    }}
                >
                    👷 Garbage Collectors
                </button>
            </div>


            <div className="content">


                <div
                style={{
                    display: "grid",
                    gridTemplateColumns: "280px minmax(0, 1fr) 280px",
                    gap: "20px",
                    width: "100%",
                    alignItems: "stretch"
                }}
            >
                                    


                    {/* =================================
                        LEFT — TRACKED PEOPLE
                    ================================= */}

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
    boxSizing: "border-box"
}}
                    >

                        <div
    style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        marginBottom: "15px"
    }}
>
    <h2
        style={{
            margin: 0,
            color: "#111827"
        }}
    >
        Tracked People
    </h2>

    <span
        style={{
            background: "#111827",
            color: "#ffffff",
            padding: "5px 10px",
            borderRadius: "20px",
            fontSize: "13px",
            fontWeight: "bold"
        }}
    >
        {people.length}
    </span>
</div>


                        


                        {people.length > 0 ? (

                            people.map((person) => (

                                <div
                                    key={person.id}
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

                                        <strong>
                                            Person ID
                                        </strong>

                                        <strong>
                                            #{person.id}
                                        </strong>

                                    </div>


                                    <div
                                        style={{
                                            marginTop: "8px",
                                            fontSize: "13px",
                                            color: "#4b5563"
                                        }}
                                    >

                                        Type: Person

                                    </div>


                                    <div
                                        style={{
                                            marginTop: "4px",
                                            fontSize: "13px",
                                            color: "#4b5563"
                                        }}
                                    >

                                        Confidence:{" "}

                                        <strong>
                                            {Math.round(
                                                person.confidence * 100
                                            )}%
                                        </strong>

                                    </div>


                                    <div
                                        style={{
                                            marginTop: "4px",
                                            fontSize: "12px",
                                            color: "#6b7280"
                                        }}
                                    >

                                        Track active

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

                                No people detected.

                            </div>

                        )}

                    </div>


                    {/* =================================
                        CENTER — CAMERA
                    ================================= */}

                    <div
                        
    style={{
        width: "100%",
        minWidth: 0
    }}
>

                        <CameraPreview
                            previewMessage={
                                previewMessage
                            }
                            recording={
                                recording
                            }
                        />

                    </div>


                    {/* =================================
                        RIGHT — TRACKING SUMMARY
                    ================================= */}

                    <div
    style={{
        width: "100%",
        minWidth: 0
    }}
>

                        <div
                            style={{
                                background: "#ffffff",
                                borderRadius: "12px",
                                padding: "20px",
                                color: "#111827"
                            }}
                        >

                            <h2
                                style={{
                                    marginTop: 0
                                }}
                            >
                                Person Tracking
                            </h2>


                            <hr />


                            <p>
                                <strong>
                                    People Detected:
                                </strong>{" "}

                                {people.length}

                            </p>


                            <p>
                                <strong>
                                    Tracking:
                                </strong>{" "}

                                {streaming
                                    ? "Active"
                                    : "Inactive"}

                            </p>


                            <p>
                                <strong>
                                    Tracker:
                                </strong>{" "}

                                BoT-SORT

                            </p>


                            <p>
                                <strong>
                                    Detection:
                                </strong>{" "}

                                YOLO11n

                            </p>


                            <hr />


                            <h3>
                                Active IDs
                            </h3>


                            {people.length > 0 ? (

                                people.map(
                                    (person) => (

                                        <div
                                            key={person.id}
                                            style={{
                                                padding: "10px",
                                                marginBottom: "8px",
                                                borderRadius: "6px",
                                                background: "#f3f4f6"
                                            }}
                                        >

                                            ID #{person.id}

                                            <span
                                                style={{
                                                    float: "right",
                                                    fontWeight: "bold"
                                                }}
                                            >

                                                {Math.round(
                                                    person.confidence * 100
                                                )}%

                                            </span>

                                        </div>

                                    )
                                )

                            ) : (

                                <p
                                    style={{
                                        color: "#6b7280"
                                    }}
                                >
                                    No active tracks.
                                </p>

                            )}

                        </div>

                    </div>

                </div>

            </div>


            {/* =================================
                STATUS
            ================================= */}

            <StatusCards
                fps={fps}
                resolution={resolution}
                recording={recording}
                duration={duration}
                frames={frames}
            />


            {/* =================================
                CONTROLS
            ================================= */}

            <ControlPanel
                cameraConnected={
                    cameraConnected
                }

                recording={
                    recording
                }

                onConnect={
                    handleConnect
                }

                onStart={
                    handleStartStreaming
                }

                onStop={
                    handleStopStreaming
                }

                
            />

        </div>

    );

}


export default Dashboard;