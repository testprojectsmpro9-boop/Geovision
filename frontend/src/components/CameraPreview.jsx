import { API_BASE } from "../api";

function CameraPreview({
    previewMessage,
    recording,
    feedPath = "/video_feed",
    session = 0,
    children = null,
}) {

    // One URL per streaming session. A per-render timestamp gave the MJPEG
    // <img> a new src on every parent re-render, reconnecting the stream.
    const feedUrl = recording ? `${API_BASE}${feedPath}?session=${session}` : null;

    return (
        <div className="panel preview">

            <h2 className="preview-title">
                LIVE CAMERA PREVIEW
            </h2>

            {/* Relative so an overlay (children) can sit exactly over the feed. */}
            <div className="preview-screen" style={{ position: "relative" }}>

                {feedUrl ? (
                    <img
                        src={feedUrl}
                        alt="Live Camera"
                        style={{
                            width: "100%",
                            height: "100%",
                            objectFit: "contain",
                            display: "block"
                        }}
                    />
                ) : (
                    <div className="preview-placeholder">
                        {previewMessage}
                    </div>
                )}

                {feedUrl && children}

            </div>

            <div className="preview-footer">
                {previewMessage}
            </div>

        </div>
    );
}

export default CameraPreview;
