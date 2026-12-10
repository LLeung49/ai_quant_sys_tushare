import { z } from "zod";

export type SectionType = "sector" | "etf" | "stock";
export type Availability = "available" | "partial" | "not_available";
export type Selection = { asOfDate: string; level: number; sectorName?: string };
const availability = z.enum(["available", "partial", "not_available"]);
const row = z.object({
  sector_name: z.string(), etf_code: z.string().optional(), etf_name: z.string().nullable().optional(),
  stock_code: z.string().optional(), stock_name: z.string().nullable().optional(),
  candidate_status: z.string().nullable().optional(), candidate_score: z.number().nullable().optional(),
  rank_in_sector: z.number().nullable().optional(), availability,
  quality_reasons: z.array(z.string()).optional(), reasons_json: z.array(z.unknown()).optional(),
  risk_flags_json: z.array(z.unknown()).optional(), feature_json: z.record(z.string(),z.unknown()).optional(),
}).passthrough();
export type ResearchRow = z.infer<typeof row>;
const response = z.object({
  as_of_date:z.string(), sector_level:z.number(), availability,
  opportunities:z.array(row).optional(), candidates:z.array(row).optional(),
  quality_reasons:z.array(z.string()).optional(),
  sectors:z.array(z.object({sector_name:z.string(),availability,quality_reasons:z.array(z.string()).optional()}).passthrough()).optional(),
  medium_run_id:z.string().nullable().optional(), short_run_id:z.string().nullable().optional(),
}).passthrough();
export type ResearchSection = { availability:Availability; rows:ResearchRow[]; qualityReasons:string[]; sectors:{sector_name:string;availability:Availability;quality_reasons?:string[]}[]; mediumRunId:string|null; shortRunId:string|null };
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
export async function fetchResearchSection(type:SectionType, selection:Selection, signal?:AbortSignal):Promise<ResearchSection> {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(selection.asOfDate) || ![1,2].includes(selection.level)) throw new Error("日期或层级无效");
  const names={sector:"opportunities",etf:"etf-references",stock:"stock-candidates"};
  const params=new URLSearchParams({as_of_date:selection.asOfDate,level:String(selection.level),source_stage:"tushare"});
  if (type!=="etf" && selection.sectorName?.trim()) params.set("sector_name",selection.sectorName.trim());
  const result=await fetch(`${apiBaseUrl}/api/v1/sector-rotation/research/${names[type]}?${params}`,{signal});
  if (!result.ok) throw new Error(`接口返回 HTTP ${result.status}；请检查本机服务是否已更新并重启`);
  const raw=await result.json();
  if(type==="etf") {
    const data=z.object({availability,references:z.array(z.record(z.string(),z.unknown())),quality_reasons:z.array(z.string()).optional()}).parse(raw);
    const rows=data.references.map(r=>({...r,sector_name:typeof r.sector_name==="string"?r.sector_name:String(r.source_sector_label??"未归类"),availability:"partial" as const,etf_code:typeof r.etf_code==="string"?r.etf_code:undefined,etf_name:typeof r.etf_name==="string"?r.etf_name:undefined}));
    return {availability:data.availability,rows,qualityReasons:data.quality_reasons??[],sectors:[],mediumRunId:null,shortRunId:null};
  }
  const data=response.parse(raw);
  const rows=type==="sector"?data.opportunities:data.candidates;
  if (!rows) throw new Error("研究数据格式不完整");
  if (rows.some(r=>type==="stock"?!r.stock_code:false)) throw new Error("研究标的代码缺失");
  return {availability:data.availability,rows,qualityReasons:data.quality_reasons??[],sectors:data.sectors??[],mediumRunId:data.medium_run_id??null,shortRunId:data.short_run_id??null};
}
export function sectionMessage(state:Availability,count:number):string {
  if (count) return "";
  return state==="available"?"无候选":state==="partial"?"数据部分可用，当前无可展示候选":"数据不可用";
}
export function resolveSectorCode(rows:{sector_name?:string;sector_code?:string|null}[],name:string):string|null {
  const matches=rows.filter(r=>r.sector_name===name);
  return matches.length===1 && matches[0].sector_code?.trim()?matches[0].sector_code.trim():null;
}
export function selectDate(dates:string[],current:string):string { return dates.includes(current)?current:[...dates].sort().at(-1)??""; }
export function researchQueryKey(type:SectionType, selection:Selection) {
  return ["research",type,selection.asOfDate,selection.level,"tushare",selection.sectorName??""] as const;
}
export function marketSelection(type:SectionType, row:ResearchRow, sectors:{sector_name?:string;sector_code?:string|null}[]) {
  const code=type==="sector"?resolveSectorCode(sectors,row.sector_name):type==="etf"?row.etf_code:row.stock_code;
  return code?.trim()?{entity:type,code:code.trim()}:null;
}
