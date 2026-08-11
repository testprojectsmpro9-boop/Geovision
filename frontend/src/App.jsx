import { BrowserRouter, Routes, Route } from "react-router-dom";

import Dashboard from "./pages/Dashboard";
import Frames from "./pages/Frames";

function App() {
    return (
        <BrowserRouter>
            <Routes>
                <Route path="/" element={<Dashboard />} />
                <Route path="/frames" element={<Frames />} />
            </Routes>
        </BrowserRouter>
    );
}

export default App;