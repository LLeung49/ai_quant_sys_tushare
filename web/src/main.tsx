import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { SectorRotationPage } from "./features/sector-rotation/SectorRotationPage";
createRoot(document.getElementById("root")!).render(<StrictMode><SectorRotationPage /></StrictMode>);
