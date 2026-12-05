import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SectorRotationPage } from "./features/legacy-sector-rotation/SectorRotationPage";
import { MacdPoolPage } from "./features/legacy-sector-rotation/MacdPoolPage";
import { ShortTermPage } from "./features/sector-rotation/ShortTermPage";
import { MarketDrawer } from "./features/sector-rotation/MarketDrawer";
import { fetchAvailableDates } from "./features/sector-rotation/api";
import "./legacy-rotation.css";

const queryClient = new QueryClient({defaultOptions:{queries:{retry:1}}});
function App() {
  const [page, setPage] = useState<"medium" | "short" | "macd">("medium");
  const [drawer, setDrawer] = useState(false);
  const [date, setDate] = useState("");
  useEffect(()=>{let active=true;fetchAvailableDates(2,"v1","tushare").then(result=>{if(active)setDate(result.dates[0]??"")}).catch(()=>{});return()=>{active=false}},[]);
  return <QueryClientProvider client={queryClient}><main className="app-shell"><header className="app-header"><div className="header-copy"><p className="eyebrow">AI QUANT · SECTOR ROTATION</p><h1>板块轮动</h1><p className="subtitle">只读快照与本地行情</p></div></header><nav className="workspace-tabs" aria-label="板块轮动周期"><button className={`workspace-tab ${page==="medium"?"is-active":""}`} onClick={()=>setPage("medium")}>中期轮动</button><button className={`workspace-tab ${page==="short"?"is-active":""}`} onClick={()=>setPage("short")}>短期轮动</button><button className={`workspace-tab ${page==="macd"?"is-active":""}`} onClick={()=>setPage("macd")}>MACD 标的池</button><button className="workspace-tab" onClick={()=>setDrawer(true)}>股票 / ETF 行情</button></nav>{page === "medium" ? <SectorRotationPage /> : page === "short" ? <ShortTermPage /> : <MacdPoolPage />}{drawer&&<section><label>截止日期 <input type="date" value={date} onChange={e=>setDate(e.target.value)}/></label><MarketDrawer date={date} level={2} source="tushare" onClose={()=>setDrawer(false)}/></section>}</main></QueryClientProvider>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
