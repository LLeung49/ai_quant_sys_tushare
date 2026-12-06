import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchAvailableDates } from "../../sector-rotation/api";
import { selectDate } from "./api";
import { SectorResearchCockpit } from "./SectorResearchCockpit";

export function ResearchCockpitPage() {
  const [level,setLevel]=useState<1|2>(2);
  const [selectedDate,setSelectedDate]=useState("");
  const [sectorName,setSectorName]=useState("");
  const [sectorInput,setSectorInput]=useState("");
  const dates=useQuery({queryKey:["research-dates",level,"tushare"],queryFn:()=>fetchAvailableDates(level,"v1","tushare")});
  const values:string[]=Array.isArray(dates.data?.dates)?dates.data.dates:[];
  const date=selectDate(values,selectedDate);
  return <div className="research-cockpit-page"><header><h2>研究驾驶舱</h2><p>只读本地研究结果，所选历史日期按当前本地数据即时计算。</p></header>
    <div className="research-date-bar"><div className="research-date-controls research-controls"><label>行业级别 <select value={level} onChange={e=>setLevel(Number(e.target.value) as 1|2)}><option value={1}>一级</option><option value={2}>二级</option></select></label>{" "}
      <label>日期 <select aria-label="研究日期" value={date} onChange={e=>setSelectedDate(e.target.value)} disabled={!values.length}><option value="">请选择</option>{[...values].sort().reverse().map(d=><option key={d} value={d}>{d}</option>)}</select></label>{" "}
      <label>精确行业 <input value={sectorInput} onChange={e=>setSectorInput(e.target.value)} placeholder="全部行业"/></label> <button onClick={()=>setSectorName(sectorInput.trim())}>筛选</button></div><span className="research-date-note">当前本地数据即时计算</span></div>
    {dates.isLoading&&<p>可用日期加载中…</p>}{dates.isError&&<p role="alert">可用日期读取失败</p>}{!dates.isLoading&&!dates.isError&&!values.length&&<p>没有可用日期</p>}
    <SectorResearchCockpit asOfDate={date} level={level} sectorName={sectorName.trim()||undefined}/>
    <section className="research-cockpit-panel"><header><div><p className="eyebrow">HUMAN RESEARCH LOG</p><h2>观察清单与人工决定</h2></div></header><div className="research-records-grid"><div><strong>观察清单</strong><p>当前无可用研究记录源。</p></div><div><strong>最近决定</strong><p>当前无可用研究记录源。</p></div></div><button disabled title="当前仅支持只读">加入自选（不可用）</button>{" "}<button disabled title="当前仅支持只读">记录决策（不可用）</button></section>
  </div>;
}
