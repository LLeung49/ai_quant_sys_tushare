import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SectorRotationPage } from "./features/legacy-sector-rotation/SectorRotationPage";
import { MacdPoolPage } from "./features/legacy-sector-rotation/MacdPoolPage";
import { ShortTermPage } from "./features/sector-rotation/ShortTermPage";
import { MarketDrawer } from "./features/sector-rotation/MarketDrawer";
import { fetchAvailableDates } from "./features/sector-rotation/api";
import { ResearchCockpitPage } from "./features/legacy-sector-rotation/research-cockpit/ResearchCockpitPage";
import "./legacy-rotation.css";

const queryClient = new QueryClient({defaultOptions:{queries:{retry:1}}});
function App() {
  const [page, setPage] = useState<"rotation" | "macd" | "research">("rotation");
  const [rotationView,setRotationView]=useState<"medium"|"short">("medium");
  const [drawer, setDrawer] = useState(false);
  const [date, setDate] = useState("");
  useEffect(()=>{let active=true;fetchAvailableDates(2,"v1","tushare").then(result=>{if(active)setDate(result.dates[0]??"")}).catch(()=>{});return()=>{active=false}},[]);
  const title=page==="macd"?"MACD 标的池":page==="research"?"研究驾驶舱":"板块轮动";
  return <QueryClientProvider client={queryClient}><main className="app-shell"><header className="app-header"><div className="brand-mark"><span>AI QUANT</span><small>RESEARCH TERMINAL</small></div><div className="header-copy"><p className="eyebrow">AI QUANT · RESEARCH TERMINAL</p><h1>{title}</h1><p className="subtitle">只读快照与本地行情</p></div><div className="header-status"><strong>只读</strong><button onClick={()=>setDrawer(true)}>股票 / ETF 行情查询</button></div></header><nav className="workspace-tabs" role="tablist" aria-label="工作区切换">{([["macd","MACD 标的池"],["rotation","板块轮动"],["research","研究驾驶舱"]] as const).map(([key,label])=><button key={key} role="tab" aria-selected={page===key} className={`workspace-tab ${page===key?"is-active":""}`} onClick={()=>setPage(key)}>{label}</button>)}</nav>{page==="rotation"?<><div className="segmented-control" aria-label="轮动视图"><button className={rotationView==="medium"?"is-active":""} onClick={()=>setRotationView("medium")}>中期</button><button className={rotationView==="short"?"is-active":""} onClick={()=>setRotationView("short")}>短期</button></div>{rotationView==="medium"?<SectorRotationPage/>:<ShortTermPage/>}</>:page==="macd"?<MacdPoolPage/>:<ResearchCockpitPage/>}{drawer&&<MarketDrawer date={date} level={2} source="tushare" onClose={()=>setDrawer(false)}/>}<footer className="disclaimer"><span>AI Quant Research · Sector Rotation V1</span><span>本页面仅供量化研究参考，不构成投资建议。</span></footer></main></QueryClientProvider>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
