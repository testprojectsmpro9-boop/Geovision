function StatusCards({
    fps,
    recording,
    frames,
    totalHouses,
    segregated,
    notSegregated
}) {

    // Camera metrics come from /demo/stats; house counts from GET /frames.
    const cards = [
        {
            title: "FPS",
            value: fps.toFixed(1)
        },
        {
            title: "RECORDING",
            value: recording ? "ON" : "OFF"
        },
        {
            title: "FRAMES",
            value: frames
        },
        {
            title: "TOTAL DETECTIONS",
            value: totalHouses
        },
        {
            title: "SEGREGATED",
            value: segregated
        },
        {
            title: "NOT SEGREGATED",
            value: notSegregated
        }
    ];

    return (

        <div
            className="panel cards"
            // One row whatever the card count (index.css fixes 5 columns).
            style={{ gridTemplateColumns: `repeat(${cards.length}, 1fr)` }}
        >

            {cards.map((card) => (

                <div
                    key={card.title}
                    className="metric-card"
                >

                    <div className="metric-title">
                        {card.title}
                    </div>

                    <div className="metric-value">
                        {card.value}
                    </div>

                </div>

            ))}

        </div>

    );

}

export default StatusCards;
