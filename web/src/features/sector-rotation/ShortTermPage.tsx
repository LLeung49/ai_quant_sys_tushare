import {ReplayView} from "./ReplayView";
import {MarketDrawer} from "./MarketDrawer";
import { useEffect, useState } from "react";
import { ApiError, fetchShortDates, fetchShortHistory, fetchShortSnapshot, type SourceStage } from "./api";

type Sector={sector_name:string; sector_code:string|null; short_term_composite:number|null; short_term_labels:string|null; short_term_intensity:string; coverage_status:string};
type Snapshot={sectors:Sector[]; availability:string; meta:Record<string,number|string[]|null>};

export function ShortTermPage(){
  const [level,setLevel]=useState(2); const [source,setSource]=useState<SourceStage>("tushare");
  const [dates,setDates]=useState<string[]>([]); const [date,setDate]=useState("");
  const [snapshot,setSnapshot]=useState<Snapshot|null>(null); const [label,setLabel]=useState("");
  const [kpi,setKpi]=useState(""); const [selected,setSelected]=useState(""); const [history,setHistory]=useState<{as_of_date:string;short_term_composite:number|null}[]>([]);
  const [error,setError]=useState(""); const [drawer,setDrawer]=useState(false); const [drawerCode,setDrawerCode]=useState(""); const [drawerDate,setDrawerDate]=useState("");
  useEffect(()=>{let active=true;setError("");setSnapshot(null);setDates([]);setDate("");fetchShortDates(level,source).then(r=>{if(active){setDates(r.dates);setDate(r.dates[0]??"");}}).catch(()=>{if(active)setError("日期查询失败，请检查本地服务");});return()=>{active=false;};},[level,source]);
  useEffect(()=>{let active=true;setSnapshot(null);setSelected("");setError("");if(date)fetchShortSnapshot(date,level,source).then(r=>{if(active)setSnapshot(r);}).catch(e=>{if(active)setError(e instanceof ApiError && e.status===404?"当前日期没有短期快照":"网络或服务错误，无法读取短期快照");});return()=>{active=false;};},[date,level,source]);
  useEffect(()=>{let active=true;setHistory([]);if(selected&&date)fetchShortHistory(selected,"1900-01-01",date,level,source).then(r=>{if(active)setHistory(r.points);}).catch(()=>{if(active)setError("行业历史读取失败或暂无数据");});return()=>{active=false;};},[selected,date,level,source]);
  const labels=["pulse_up","pulse_down","extreme_up","extreme_down","limit_cluster","limit_panic","volume_spike","short_rebound_candidate","short_breakdown_candidate"];
  const visible=snapshot?.sectors.filter(s=>!label||s.short_term_labels?.split(",").includes(label))??[];
  return <div className="rotation-page short-workbench"><header className="panel-header"><div><p>SHORT-TERM ROTATION</p><h2>短期轮动</h2></div></header><div className="research-date-bar research-date-controls">
    <label>日期 <select value={date} onChange={e=>setDate(e.target.value)}>{dates.map(d=><option key={d}>{d}</option>)}</select></label>{" "}
    <label>层级 <select value={level} onChange={e=>setLevel(Number(e.target.value))}><option value={1}>一级</option><option value={2}>二级</option></select></label>{" "}
    <label>来源 <select value={source} onChange={e=>setSource(e.target.value as SourceStage)}><option value="tushare">TuShare</option><option value="akshare_baseline">AKShare 基线</option></select></label>{" "}
    <label>标签 <select value={label} onChange={e=>setLabel(e.target.value)}><option value="">全部</option>{labels.map(x=><option key={x}>{x}</option>)}</select></label>
    </div>{error&&<p role="alert">{error}</p>}{!error&&!dates.length&&<p>暂无短期快照。</p>}
    {snapshot&&<><p>可用性：{snapshot.availability}</p><div style={{display:"flex",gap:20,flexWrap:"wrap"}}>{[["脉冲上涨","pulse_up"],["放量","volume_spike"],["涨停集群","limit_cluster"],["跌停集群","limit_panic"]].map(([title,key])=><button key={key} onClick={()=>setKpi(key)}>{title}: {snapshot.meta[key+"_count"]??"不可用"}</button>)}</div>
      {kpi && <section><h2>匹配行业</h2>{Array.isArray(snapshot.meta[kpi+"_sectors"]) ? ((snapshot.meta[kpi+"_sectors"] as string[]).length ? (snapshot.meta[kpi+"_sectors"] as string[]).map(name=><button key={name} onClick={()=>setSelected(name)}>{name}</button>) : <p>没有符合该指标的行业。</p>) : <p>指标不可用。</p>}</section>}<h2>短期异动热力图</h2>{!visible.length?<p>当前筛选无匹配行业。</p>:<div className="short-workbench-grid">{visible.map(s=><button key={s.sector_name} onClick={()=>setSelected(s.sector_name)} className={`short-workbench-tile ${s.short_term_composite==null?"is-unknown":s.short_term_composite>0?"is-up":"is-down"}`}>{s.sector_name}<br/>{s.short_term_composite==null?"不可用":s.short_term_composite.toFixed(3)}<br/>{s.short_term_labels||"无标签"}</button>)}</div>}</>}
    {selected&&<section><h2>{selected} · 短期历史</h2>{history.length?history.map(p=><p key={p.as_of_date}>{p.as_of_date}：{p.short_term_composite??"不可用"}</p>):<p>暂无历史。</p>}<button onClick={()=>{setDrawerCode(snapshot?.sectors.find(s=>s.sector_name===selected)?.sector_code??"");setDrawerDate(date);setDrawer(true)}}>打开行情抽屉</button></section>}
    <ReplayView level={level} source={source} mode="short" onOpen={(code,day)=>{setDrawerCode(code);setDrawerDate(day);setDrawer(true)}}/>{drawer&&<MarketDrawer initialCode={drawerCode} date={drawerDate} level={level} source={source} onClose={()=>setDrawer(false)}/>}
  </div>;
}
