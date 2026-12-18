import { useState, useEffect, useRef } from "react";

import Header from "../components/Header";
import CameraPreview from "../components/CameraPreview";
import StatusCards from "../components/StatusCards";
import ControlPanel from "../components/ControlPanel";
import RecentHouses from "../components/RecentHouses";
import SystemStatus from "../components/SystemStatus";
import LocationPusher from "../components/LocationPusher";
import PropertyCard from "../components/PropertyCard";
import DetectionOverlay from "../components/DetectionOverlay";
import SelectedHouseCard from "../components/SelectedHouseCard";
import LiveHousesList from "../components/LiveHousesList";

import {
    API_BASE,
    NOT_SEGREGATED,
    SEGREGATED,
    displayStatus,
    getJSON,
    houseKey,
    markNotSegregated,
} from "../api";

// Property data is persisted, not live -- a slow refresh is plenty.
const PROPERTY_POLL_MS = 5000;

// Dashboard camera controls drive the house/building demo pipeline only.
// The person-tracking pipeline keeps its own /start, /stop, /stats, /video_feed.
const DEMO = {
    connect: "/demo/connect",
    start: "/demo/start",
    stop: "/demo/stop",
    stats: "/demo/stats",
    videoFeed: "/demo/video_feed",
};

// House counts are derived from the persisted GET /frames records only.
// Only an explicitly stored "Segregated" counts as segregated; unassessed
// records (no stored status) are in neither the segregated nor the
// not-segregated count.
function countHouses(houses) {
    const notSegregated = houses.filter(
        (h) => h.segregation_status === NOT_SEGREGATED
    ).length;
    return {
        total: houses.length,
        segregated: houses.filter(
            (h) => h.segregation_status === SEGREGATED
        ).length,
        notSegregated,
    };
}


function Dashboard() {

    // ==========================================
    // CAMERA STATE
    // ==========================================

    const [cameraConnected, setCameraConnected] = useState(false);

    const [streaming, setStreaming] = useState(false);

    const [fps, setFps] = useState(0);

    const [recording, setRecording] = useState(false);

    // Incremented per successful Start so each stream gets a fresh feed URL.
    const [streamSession, setStreamSession] = useState(0);

    const [frames, setFrames] = useState(0);

    const [previewMessage, setPreviewMessage] = useState(
        "Camera is currently inactive"
    );


    // ==========================================
    // HOUSE / PROPERTY STATE
    // One GET /frames poll feeds the current property, the recent houses
    // list and the house counts.
    // ==========================================

    const [houses, setHouses] = useState([]);

    const currentProperty = houses[0] ?? null;

    const houseCounts = countHouses(houses);

    const [propertyLoading, setPropertyLoading] = useState(true);

    const [propertyError, setPropertyError] = useState(null);

    // Bumped on every confirmed status change so a poll that started
    // before it cannot overwrite the new status with stale data.
    const propertyVersion = useRef(0);

    // Set by the /frames polling effect; lets an update refetch at once.
    const refreshHouses = useRef(null);


    // ==========================================
    // LIVE DETECTED HOUSES (from /demo/stats) + SELECTION
    // ==========================================

    const [liveDetections, setLiveDetections] = useState([]);

    const [frameSize, setFrameSize] = useState(null);

    // Selection is by house class: one live sighting per class, and the key
    // survives detection refreshes (box coordinates change every frame).
    const [selectedKey, setSelectedKey] = useState(null);

    // Last known box of the selected house, kept while it is out of view.
    const [selectedSnapshot, setSelectedSnapshot] = useState(null);

    const [selectionUpdating, setSelectionUpdating] = useState(false);

    const [selectionError, setSelectionError] = useState(null);

    // detection_id -> status confirmed by the backend in this session. Lets a
    // box change immediately even before /frames has been refetched.
    const [confirmedStatus, setConfirmedStatus] = useState({});

    const housesByDetection = {};
    for (const house of houses) {
        if (house.detection_id != null) housesByDetection[house.detection_id] = house;
    }

    // Persisted status of one live box; null while it has no record.
    // Citizen and coordinate fields come only from that box's own /frames
    // record (joined by detection_id); they stay null when the record has
    // none or has not been fetched yet -- nothing is inferred.
    const withStatus = (box) => {
        if (!box) return null;
        if (box.detection_id == null) {
            return {
                ...box,
                segregation_status: null,
                owner_name: null,
                latitude: null,
                longitude: null,
            };
        }
        const record = housesByDetection[box.detection_id];
        return {
            ...box,
            property_label: box.property_label ?? record?.property_label ?? null,
            owner_name: record?.owner_name ?? null,
            latitude: record?.latitude ?? null,
            longitude: record?.longitude ?? null,
            segregation_status: displayStatus(
                confirmedStatus[box.detection_id] ??
                record?.segregation_status
            ),
        };
    };

    const liveHouses = liveDetections.map(withStatus);

    const selectedLive = selectedKey
        ? liveHouses.find((box) => houseKey(box.class_name) === selectedKey)
        : null;

    const selectedHouse = selectedLive ?? withStatus(selectedSnapshot);


    // ==========================================
    // FETCH CAMERA STATS
    // ==========================================

    useEffect(() => {

        if (!streaming) return;


        const fetchStats = async () => {

            try {

                const data = await getJSON(DEMO.stats);


                setFps(Number(data.fps) || 0);

                setRecording(Boolean(data.running));

                setFrames(data.frames ?? 0);

                const boxes = Array.isArray(data.detections) ? data.detections : [];

                setLiveDetections(boxes);

                setFrameSize(data.frame_size ?? null);

                // Keep the selected house's last known box current.
                setSelectedSnapshot((prev) =>
                    prev
                        ? boxes.find(
                            (box) => houseKey(box.class_name) === houseKey(prev.class_name)
                        ) ?? prev
                        : prev
                );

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
    // FETCH HOUSES
    // GET /frames is newest-first; the first record is the current property.
    // ==========================================

    useEffect(() => {

        let cancelled = false;

        const fetchCurrentProperty = async () => {

            const version = propertyVersion.current;

            try {

                const data = await getJSON("/frames");

                if (cancelled || version !== propertyVersion.current) return;

                setHouses(Array.isArray(data) ? data : []);

                setPropertyError(null);

            }

            catch (err) {

                if (!cancelled) setPropertyError(err.message);

            }

            finally {

                if (!cancelled) setPropertyLoading(false);

            }

        };


        fetchCurrentProperty();

        refreshHouses.current = fetchCurrentProperty;


        const interval = setInterval(
            fetchCurrentProperty,
            PROPERTY_POLL_MS
        );


        return () => {
            cancelled = true;
            refreshHouses.current = null;
            clearInterval(interval);
        };

    }, []);


    // ==========================================
    // SELECTED HOUSE -> NOT SEGREGATED
    // Exactly one detection, by detection_id; property_id is never changed.
    // ==========================================

    const handleSelectHouse = (box) => {
        setSelectedKey(houseKey(box.class_name));
        setSelectedSnapshot(box);
        setSelectionError(null);
    };

    const handleClearSelection = () => {
        setSelectedKey(null);
        setSelectedSnapshot(null);
        setSelectionError(null);
    };

    const handleMarkSelectedNotSegregated = async () => {

        const target = selectedHouse;

        if (
            !target ||
            target.detection_id == null ||
            target.property_id == null ||
            selectionUpdating
        ) return;

        setSelectionUpdating(true);

        setSelectionError(null);

        try {

            const confirmed = await markNotSegregated({
                detection_id: target.detection_id,
            });

            propertyVersion.current += 1;

            setConfirmedStatus((prev) => ({
                ...prev,
                [confirmed.detection_id]: confirmed.status,
            }));

            setHouses((prev) =>
                prev.map((house) =>
                    house.detection_id === confirmed.detection_id
                        ? { ...house, segregation_status: confirmed.status }
                        : house
                )
            );

            refreshHouses.current?.();

        }

        catch (err) {

            setSelectionError(err.message);

        }

        finally {

            setSelectionUpdating(false);

        }

    };


    // ==========================================
    // CONNECT CAMERA
    // ==========================================

    const handleConnect = async () => {

        try {

            const response = await fetch(
                `${API_BASE}${DEMO.connect}`,
                {
                    method: "POST"
                }
            );


            if (!response.ok) {

                throw new Error(
                    "Connection failed"
                );

            }


            const data = await response.json().catch(() => ({}));
            const connected = Boolean(data.camera);

            setCameraConnected(connected);

            setPreviewMessage(
                connected ? "Camera Connected" : (data.detail || "Camera not connected")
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
                `${API_BASE}${DEMO.start}`,
                {
                    method: "POST"
                }
            );


            if (!response.ok) {

                throw new Error(
                    "Failed to start streaming"
                );

            }


            setStreamSession((n) => n + 1);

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
                `${API_BASE}${DEMO.stop}`,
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

            setFps(0);

            setLiveDetections([]);

            setFrameSize(null);

            handleClearSelection();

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
                        LEFT — RECENT HOUSES (from GET /frames)
                    ================================= */}

                    <RecentHouses houses={houses} error={propertyError} />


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
                            feedPath={DEMO.videoFeed}
                            session={streamSession}
                        >
                            <DetectionOverlay
                                detections={liveHouses}
                                frameSize={frameSize}
                                selectedKey={selectedKey}
                                onSelect={handleSelectHouse}
                            />
                        </CameraPreview>

                    </div>


                    {/* =================================
                        RIGHT — SUBSYSTEM DIAGNOSTICS
                    ================================= */}

                    <div
                        style={{
                            width: "100%",
                            minWidth: 0,
                            minHeight: 0,
                            overflowY: "auto"
                        }}
                    >

                        <LiveHousesList
                            houses={liveHouses}
                            selectedKey={selectedKey}
                            onSelect={handleSelectHouse}
                        />

                        <SelectedHouseCard
                            house={selectedHouse}
                            inView={Boolean(selectedLive)}
                            updating={selectionUpdating}
                            error={selectionError}
                            onMarkNotSegregated={handleMarkSelectedNotSegregated}
                            onClear={handleClearSelection}
                        />

                        {/* Read-only: the latest recorded house, not the
                            selected one. Reporting is on SelectedHouseCard. */}
                        <PropertyCard
                            property={currentProperty}
                            loading={propertyLoading}
                            error={propertyError}
                        />

                        <SystemStatus />

                        <LocationPusher source="PHONE" />

                    </div>

                </div>

            </div>


            {/* =================================
                STATUS
            ================================= */}

            <StatusCards
                fps={fps}
                recording={recording}
                frames={frames}
                totalHouses={houseCounts.total}
                segregated={houseCounts.segregated}
                notSegregated={houseCounts.notSegregated}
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