import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { SectorRotationPage } from "./features/sector-rotation/SectorRotationPage";
import { ShortTermPage } from "./features/sector-rotation/ShortTermPage";
function App() {
  const [page, setPage] = useState<"medium" | "short">("medium");
  return <><nav aria-label="板块轮动周期"><button onClick={()=>setPage("medium")}>中期</button><button onClick={()=>setPage("short")}>短期</button></nav>{page === "medium" ? <SectorRotationPage /> : <ShortTermPage />}</>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
