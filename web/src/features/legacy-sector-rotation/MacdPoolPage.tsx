import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { TradingCalendar } from './filters/TradingCalendar';
import { requestJson } from './api';
import { MacdPoolChart } from './MacdPoolChart';
import { MarketDrawer } from '../sector-rotation/MarketDrawer';
import { fetchSnapshot } from '../sector-rotation/api';
import { SectorDetailDrawer, type DetailSector } from './detail/SectorDetailDrawer';
import type { MacdPoint, MacdTrajectory } from './macdPoolOption';

type Row = {entity_type:string;stock_code:string;stock_name:string|null;adx_14:number|null;kama_efficiency:number|null;vol_ratio:number|null;change_pct:number|null;gc_offset:number|null;gc_label?:string|null};
function trajectoryState(points:MacdTrajectory['points']):string {
  const valid=points.filter(p=>p.er!=null&&p.adx!=null);
  if(valid.length<2)return '轨迹数据不足';
  const first=valid[0],last=valid[valid.length-1];
  const er=Number(last.er)-Number(first.er),adx=Number(last.adx)-Number(first.adx);
  if(er>=.05&&adx>=2)return '趋势强化';
  if(er<=-.05&&adx<=-2)return '趋势走弱';
  if(er>=.05&&adx<2)return '效率先行';
  if(er<-.05&&adx>=2)return '强度上升但变乱';
  return '结构迁移';
}
type Response = {groups:Record<string,Row[]>;quality:Record<string,number>};
export function MacdPoolPage() {
  const [chosen,setChosen]=useState('');
  const [selected,setSelected]=useState<Row|null>(null);
  const [drawer,setDrawer]=useState(false);
  const [month,setMonth]=useState(new Date().toISOString().slice(0,7));
  const dates=useQuery({queryKey:['macd-dates'],queryFn:()=>requestJson('/api/v1/sector-rotation/macd-pool-dates',{level:2}) as Promise<{dates:string[]}>});
  const date=chosen || dates.data?.dates[0] || '';
  useEffect(()=>{if(date)setMonth(date.slice(0,7));},[date]);
  const l1=useQuery({queryKey:['macd-pool',date,1],queryFn:()=>requestJson('/api/v1/sector-rotation/macd-pool',{as_of_date:date,level:1}) as Promise<Response>,enabled:!!date});
  const l2=useQuery({queryKey:['macd-pool',date,2],queryFn:()=>requestJson('/api/v1/sector-rotation/macd-pool',{as_of_date:date,level:2}) as Promise<Response>,enabled:!!date});
  const rows=[...(l2.data?.groups.etf??[]),...(l1.data?.groups.sector_l1??[]),...(l2.data?.groups.sector_l2??[])];
  const level=selected?.entity_type==='sector_l1'?1:2;
  const sectorSnapshot=useQuery({queryKey:['macd-sector-detail',date,level],queryFn:()=>fetchSnapshot(date,level,'v1','tushare'),enabled:!!date&&!!selected&&selected.entity_type!=='etf'});
  const detailRow=selected?.entity_type==='etf'?undefined:sectorSnapshot.data?.sectors?.find((r:{sector_code?:string;sector_name:string})=>r.sector_code===selected?.stock_code);
  const trail=useQuery({queryKey:['macd-trail',date,level,selected?.entity_type,selected?.stock_code],queryFn:()=>requestJson('/api/v1/sector-rotation/macd-pool-trajectory',{as_of_date:date,level,entity_type:selected!.entity_type,stock_code:selected!.stock_code,days:5}) as Promise<{trajectory:MacdTrajectory}>,enabled:!!selected&&!!date});
  const points:MacdPoint[]=rows.filter(r=>r.adx_14!=null&&r.kama_efficiency!=null&&r.vol_ratio!=null&&r.change_pct!=null).map(r=>({name:r.stock_name??r.stock_code,code:`${r.entity_type}:${r.stock_code}`,er:Number(r.kama_efficiency),adx:Number(r.adx_14),volume:Number(r.vol_ratio),momentum:Number(r.change_pct),gcAge:r.gc_offset,entityType:r.entity_type}));
  const score=(r:Row)=>r.adx_14==null||r.kama_efficiency==null?Number.NEGATIVE_INFINITY:Number(r.adx_14)*Number(r.kama_efficiency);
  const sorted=[...rows].sort((a,b)=>score(b)-score(a));
  return <section className="rotation-page macd-pool-page" aria-label="MACD 标的池"><header className="panel-header macd-pool-header"><div><p>MACD POOL</p><h2>MACD 标的池</h2></div><TradingCalendar displayedMonth={month} onDisplayedMonthChange={setMonth} tradeDates={dates.data?.dates??[]} snapshotDates={dates.data?.dates??[]} selectedDate={date} onDateChange={d=>{setChosen(d);setSelected(null)}} /></header>
    {dates.isError||l1.isError||l2.isError?<p role="alert">标的池未生成或读取失败</p>:null}{!date&&!dates.isLoading?<p>尚无已生成日期</p>:null}{date&&!rows.length&&!l1.isLoading&&!l2.isLoading?<p>当日无入池标的</p>:null}
    {l2.data?.quality&&<p>数据覆盖：{l2.data.quality.partial_sector_included??0} 个行业历史含部分数据；{l2.data.quality.stale_etf??0} 只 ETF 目标日行情缺失，{l2.data.quality.unknown_etf_name??0} 只 ETF 名称无法确认，均未纳入。</p>}
    <MacdPoolChart points={points} trajectory={trail.data?.trajectory} selectedCode={selected?`${selected.entity_type}:${selected.stock_code}`:null} onSelect={key=>{setSelected(rows.find(r=>`${r.entity_type}:${r.stock_code}`===key)??null);setDrawer(true)}} />
    {selected&&<p>{selected.stock_name??selected.stock_code}：{(trail.data?.trajectory.points.length??0)<2?'轨迹数据不足':`${trail.data?.trajectory.points.length} 日真实轨迹 · ${trajectoryState(trail.data!.trajectory.points)}`} <button onClick={()=>setDrawer(true)}>查看行情</button></p>}
    <div className="macd-ranking-grid">{(['etf','sector_l1','sector_l2'] as const).map(group=><article className="content-panel macd-ranking-panel" key={group}><header className="panel-header"><h3>{group==='etf'?'ETF':group==='sector_l1'?'申万一级':'申万二级'}</h3><span>{sorted.filter(r=>r.entity_type===group).length} 个命中</span></header><div className="macd-ranking">{sorted.filter(r=>r.entity_type===group).map((r,index)=><button className={["macd-ranking__row",selected?.stock_code===r.stock_code&&selected?.entity_type===r.entity_type?"is-selected":"",r.gc_offset===0||r.gc_label==="T-0"?"is-new-entry":""].filter(Boolean).join(" ")} key={`${r.entity_type}:${r.stock_code}`} onClick={()=>{setSelected(r);setDrawer(true)}}><span className="macd-ranking__rank">{index+1}</span><span className="macd-ranking__name">{r.stock_name??r.stock_code}<small>{r.stock_code}</small></span><span className="macd-ranking__phase">{r.gc_label??(r.gc_offset==null?"—":`T-${r.gc_offset}`)}</span><strong>{r.adx_14==null||r.kama_efficiency==null?"指标不足":(Number(r.adx_14)*Number(r.kama_efficiency)).toFixed(2)}</strong><span className="macd-ranking__metrics">ER {r.kama_efficiency==null?"—":Number(r.kama_efficiency).toFixed(2)} · ADX {r.adx_14==null?"—":Number(r.adx_14).toFixed(1)} · 量比 {r.vol_ratio??"—"}</span></button>)}</div></article>)}</div>
    {drawer&&selected&&(detailRow?<SectorDetailDrawer key={`${selected.stock_code}:${date}`} sector={detailRow as DetailSector} level={level as 1|2} asOfDate={date} isLatestDate={date===dates.data?.dates[0]} onClose={()=>{setDrawer(false);setSelected(null)}}/>:<MarketDrawer key={`${selected.entity_type}:${selected.stock_code}:${date}`} date={date} level={level} source="tushare" initialCode={selected.stock_code} initialEntity={selected.entity_type==='etf'?'etf':'sector'} onClose={()=>{setDrawer(false);setSelected(null)}}/>)}
  </section>;
}
