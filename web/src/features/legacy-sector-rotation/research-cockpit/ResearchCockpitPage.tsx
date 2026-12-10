import {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {fetchAvailableDates,fetchSnapshot} from '../../sector-rotation/api';
import {selectDate} from './api';
import {SectorResearchCockpit} from './SectorResearchCockpit';

export function ResearchCockpitPage(){
 const [level,setLevel]=useState<1|2>(2);const [selectedDate,setSelectedDate]=useState('');const [selectedSector,setSelectedSector]=useState('');
 const dates=useQuery({queryKey:['research-dates',level,'tushare'],queryFn:()=>fetchAvailableDates(level,'v1','tushare')});
 const values:string[]=Array.isArray(dates.data?.dates)?dates.data.dates:[];const date=selectDate(values,selectedDate);
 const snapshot=useQuery({queryKey:['research-sector-codes',date,level,'tushare'],queryFn:({signal})=>fetchSnapshot(date,level,'v1','tushare',signal),enabled:!!date});
 const sectors:Array<{sector_name?:string;coverage_ratio?:number|null;coverage_status?:string|null}>=Array.isArray(snapshot.data?.sectors)?snapshot.data.sectors:[];const matched=sectors.filter(r=>r.sector_name===selectedSector);const coverage=matched.length===1?matched[0]:undefined;
 return <div className="research-cockpit-page research-workspace"><div className="research-topbar">
   <div className="research-topbar-title"><strong>研究驾驶舱</strong><small>SECTOR RESEARCH</small></div>
   <label>日期 <select aria-label="研究日期" value={date} disabled={!values.length} onChange={e=>setSelectedDate(e.target.value)}><option value="">请选择</option>{[...values].sort().reverse().map(d=><option key={d} value={d}>{d}</option>)}</select></label>
   <label>行业级别 <select aria-label="行业级别" value={level} onChange={e=>setLevel(Number(e.target.value) as 1|2)}><option value={1}>一级</option><option value={2}>二级</option></select></label>
   <details className="research-data-note"><summary>只读本地数据 · 数据说明</summary><div>所选日期基于当前本地数据计算，非历史冻结记录或严格时点数据。中短期快照及成员、行情覆盖可能不完整。{selectedSector||"当前行业"}的中期快照覆盖率：{typeof coverage?.coverage_ratio==='number'?`${(coverage.coverage_ratio*100).toFixed(1)}%`:'未知'}；覆盖状态：{coverage?.coverage_status==='complete'?'完整':coverage?.coverage_status==='partial'?'部分可用':coverage?.coverage_status??'未知'}。短期和证券级质量请查看各页签及原始证据；ETF 参考为人工维护、待核验资料。当前不提供持仓、自选或决策写入。</div></details>
 </div>{dates.isLoading&&<p>可用日期加载中…</p>}{dates.isError&&<p role="alert">可用日期读取失败</p>}{!dates.isLoading&&!dates.isError&&!values.length&&<p>没有可用日期</p>}
 <SectorResearchCockpit asOfDate={date} level={level} onSelectionChange={setSelectedSector}/></div>;
}
