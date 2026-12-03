export type SourceStage="akshare_baseline"|"tushare";
export interface SectorPoint {sector_name:string;score_eligible:boolean;coverage_status:string;composite_rank:number|null;composite_score:number|null;phase_confirmed:string|null;lifecycle_state:string|null;data_source:string}
export class ApiError extends Error { constructor(public status:number, public code:string, message:string){super(message);} }
const base=import.meta.env.VITE_API_BASE_URL??"http://127.0.0.1:8000";
async function read(path:string,query:Record<string,string|number>|URLSearchParams,signal?:AbortSignal){const q=query instanceof URLSearchParams?query:new URLSearchParams(Object.entries(query).map(([k,v])=>[k,String(v)]));const r=await fetch(base+path+"?"+q,{signal});const body=await r.json();if(!r.ok)throw new ApiError(r.status,body?.error?.code??"API_ERROR",body?.error?.message??"API error");return body;}
const prefix="/api/v1/sector-rotation";
export const fetchAvailableDates=(level:number,model_version:string,source_stage:SourceStage)=>read(prefix+"/available-dates",{level,model_version,source_stage});
export const fetchSnapshot=(as_of_date:string,level:number,model_version:string,source_stage:SourceStage,signal?:AbortSignal)=>read(prefix+"/snapshot",{as_of_date,level,model_version,source_stage},signal);
export const fetchCalendarAvailability=(start_date:string,end_date:string,level:number,model_version:string,source_stage:SourceStage)=>read(prefix+"/calendar-availability",{start_date,end_date,level,model_version,source_stage});
export const fetchSectorHistory=(sectorNames:string[],start_date:string,end_date:string,level:number,model_version:string,source_stage:SourceStage)=>{if(sectorNames.length<1||sectorNames.length>5)throw new Error("轨迹最多选择 5 个行业，且至少选择 1 个行业");const query=new URLSearchParams({start_date,end_date,level:String(level),model_version,source_stage});sectorNames.forEach(name=>query.append("sector_name",name));return read(prefix+"/sector-history",query);};
export const fetchReplay=(start_date:string,end_date:string,level:number,model_version:string,source_stage:SourceStage)=>read(prefix+"/replay",{start_date,end_date,level,model_version,source_stage});

const shortPrefix=prefix+"/short-term";
export const fetchShortDates=(level:number,source_stage:SourceStage)=>read(shortPrefix+"/available-dates",{level,model_version:source_stage==="tushare"?"v2_short_term_pit_v1":"v2_short_term",source_stage});
export const fetchShortSnapshot=(as_of_date:string,level:number,source_stage:SourceStage)=>read(shortPrefix+"/snapshot",{as_of_date,level,model_version:source_stage==="tushare"?"v2_short_term_pit_v1":"v2_short_term",source_stage});
export const fetchShortHistory=(sectorName:string,start_date:string,end_date:string,level:number,source_stage:SourceStage)=>read(shortPrefix+"/history",{sector_names:sectorName,start_date,end_date,level,model_version:source_stage==="tushare"?"v2_short_term_pit_v1":"v2_short_term",source_stage});
export const fetchShortLeaders=(as_of_date:string,level:number,source_stage:SourceStage,labels:string[]=[],min_intensity="none")=>{const q=new URLSearchParams({as_of_date,level:String(level),model_version:source_stage==="tushare"?"v2_short_term_pit_v1":"v2_short_term",source_stage,min_intensity});labels.forEach(label=>q.append("labels",label));return read(shortPrefix+"/leaders",q);};
