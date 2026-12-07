import { useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { fetchSnapshot } from "../../sector-rotation/api";
import { MarketDrawer } from "../../sector-rotation/MarketDrawer";
import { fetchResearchSection, marketSelection, researchQueryKey, sectionMessage, type SectionType } from "./api";
import { ResearchStatusBadge } from "./ResearchStatusBadge";

const definitions: {type:SectionType;label:string}[]=[{type:"sector",label:"板块机会"},{type:"etf",label:"ETF 候选"},{type:"stock",label:"趋势个股"}];
type MarketSelection={entity:"sector"|"stock"|"etf";code:string};
export function SectorResearchCockpit({ asOfDate, level = 2, sectorName }: { asOfDate: string; level?: number; sectorName?: string }) {
  const [market,setMarket]=useState<MarketSelection|null>(null);
  const selection={asOfDate,level,sectorName};
  const queries=useQueries({queries:definitions.map(({type})=>({queryKey:researchQueryKey(type,selection),queryFn:({signal}:{signal:AbortSignal})=>fetchResearchSection(type,selection,signal),enabled:!!asOfDate}))});
  const snapshot=useQuery({queryKey:["research-sector-codes",asOfDate,level,"tushare"],queryFn:({signal})=>fetchSnapshot(asOfDate,level,"v1","tushare",signal),enabled:!!asOfDate});
  const snapshotRows:Array<{sector_name?:string;sector_code?:string|null}>=Array.isArray(snapshot.data?.sectors)?snapshot.data.sectors:[];
  return <section className="research-cockpit-panel"><header><div><p className="eyebrow">RESEARCH · READ ONLY</p><h2>{sectorName??"研究候选"}</h2></div><ResearchStatusBadge /></header>
    <p>所选日期按当前本地数据即时计算，并非历史冻结记录或严格 PIT。</p>
    <div className="research-summary-grid" aria-label="研究机会摘要">{definitions.map(({label},i)=>{const q=queries[i];return <div className="research-summary-item" key={label}><span>{label}</span><strong>{q.isLoading?"加载中":q.isError?"读取失败":q.data?.availability==="available"?q.data.rows.length:q.data?.availability==="partial"?`${q.data.rows.length}（部分）`:"不可用"}</strong></div>})}<div className="research-summary-item"><span>修复个股</span><strong>不可用</strong></div></div>
    <div className="research-candidate-sections">{definitions.map(({type,label},index)=>{
      const q=queries[index]; const data=q.data;
      return <section key={type} className="research-section"><h3>{label}</h3>
        {!asOfDate?<p>请选择可用日期</p>:q.isLoading?<p>加载中…</p>:q.isError?<p role="alert">数据读取失败</p>:data?<>
          <ResearchStatusBadge status={data.availability}/>
          {data.qualityReasons.map((reason,i)=><p key={i}>质量：{reason}</p>)}
          {data.sectors.filter(s=>s.quality_reasons?.length).map((s,i)=><p key={i}>{s.sector_name}：{s.quality_reasons!.join("、")}</p>)}
          <small>中期运行：{data.mediumRunId??"未知"} · 短期运行：{data.shortRunId??"未知"}</small>
          {sectionMessage(data.availability,data.rows.length)&&<p>{sectionMessage(data.availability,data.rows.length)}</p>}
          <div className="research-candidate-list">{data.rows.map((r,i)=>{
            const selected=marketSelection(type,r,snapshotRows); const code=selected?.code;
            const name=type==="sector"?r.sector_name:type==="etf"?(r.etf_name||r.etf_code):(r.stock_name||r.stock_code);
            return <article className="research-candidate-row" key={`${type}:${r.sector_name}:${code??""}:${i}`}><div className="research-security"><strong>{name}</strong><small>{type!=="sector"?code:r.sector_name}</small><span>{r.candidate_status??"状态不可用"}</span>{type==="sector"&&typeof r.feature_json?.playbook==="string"&&<small>策略：{r.feature_json.playbook}</small>}</div><div className="research-candidate-meta"><ResearchStatusBadge status={r.availability}/><span>{r.candidate_score==null?"未评分":`score ${r.candidate_score.toFixed(3)}`}</span>{r.rank_in_sector!=null&&<span>行业排名 {r.rank_in_sector}</span>}{type==="etf"&&typeof r.feature_json?.mapping_note==="string"&&<small>{r.feature_json.mapping_note}</small>}{r.quality_reasons?.map((x,j)=><small key={j}>{x}</small>)}{r.reasons_json?.map((x,j)=><small key={`r${j}`}>{String(x)}</small>)}{r.risk_flags_json?.map((x,j)=><small key={`f${j}`}>{String(x)}</small>)}<button disabled={!code} title={!code?"缺少可唯一确认的行情代码":undefined} onClick={()=>selected&&setMarket(selected)}>查看行情</button>{!code&&<small>行情代码不可用</small>}</div></article>;
          })}</div></>:null}
      </section>;
    })}</div>
    {market&&<MarketDrawer key={`${market.entity}:${market.code}:${asOfDate}:${level}`} date={asOfDate} level={level} source="tushare" initialCode={market.code} initialEntity={market.entity} onClose={()=>setMarket(null)}/>}
  </section>;
}
