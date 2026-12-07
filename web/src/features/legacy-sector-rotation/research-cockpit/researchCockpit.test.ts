vi.mock("../../sector-rotation/MarketDrawer", () => ({ MarketDrawer: () => null }));
import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchResearchSection, resolveSectorCode, sectionMessage, selectDate, marketSelection, researchQueryKey } from "./api";

afterEach(() => vi.unstubAllGlobals());
describe("只读研究契约", () => {
  it("三个 GET 采用真实字段，不发送旧模式和修复策略", async () => {
    const responses = [
      {as_of_date:"2026-12-03",sector_level:2,availability:"partial",opportunities:[{sector_name:"行业A",candidate_score:null,candidate_status:null,availability:"partial",quality_reasons:["partial"]}]},
      {as_of_date:"2026-12-03",sector_level:2,availability:"not_available",candidates:[],quality_reasons:["mapping_missing"]},
      {as_of_date:"2026-12-03",sector_level:2,availability:"partial",candidates:[{sector_name:"行业A",stock_code:"600410.SH",stock_name:null,candidate_score:null,candidate_status:null,availability:"partial",quality_reasons:[]}]},
    ];
    const fetcher=vi.fn(async (url:string, init?:RequestInit)=>{expect(init?.method ?? "GET").toBe("GET"); expect(url).not.toMatch(/snapshot_mode|stock_repair|watchlist|decisions/); return {ok:true,json:async()=>responses.shift()} });
    vi.stubGlobal("fetch",fetcher);
    const selection={asOfDate:"2026-12-03",level:2,sectorName:"行业A"};
    expect((await fetchResearchSection("sector",selection)).rows[0].sector_name).toBe("行业A");
    expect((await fetchResearchSection("etf",selection)).availability).toBe("not_available");
    expect((await fetchResearchSection("stock",selection)).rows[0].stock_code).toBe("600410.SH");
    expect(fetcher).toHaveBeenCalledTimes(3);
  });
  it("区分有效空与 partial 空",()=>{expect(sectionMessage("available",0)).toBe("无候选");expect(sectionMessage("partial",0)).not.toBe("无候选");expect(sectionMessage("not_available",0)).not.toBe("无候选")});
  it("行业代码只使用同名唯一行",()=>{expect(resolveSectorCode([{sector_name:"A",sector_code:"801000.SI"}],"A")).toBe("801000.SI"); expect(resolveSectorCode([{sector_name:"A",sector_code:"1"},{sector_name:"A",sector_code:"2"}],"A")).toBeNull();expect(resolveSectorCode([],"A")).toBeNull()});
  it("日期保留有效选择，否则取最新",()=>{expect(selectDate(["2026-12-01","2026-12-03"],"2026-12-01")).toBe("2026-12-01");expect(selectDate(["2026-12-01","2026-12-03"],"")).toBe("2026-12-03");expect(selectDate([],"")).toBe("")});
});

describe("质量和失败边界",()=>{
  it("ETF 代码与行业原因按原值保留",async()=>{
    vi.stubGlobal("fetch",vi.fn(async()=>({ok:true,json:async()=>({as_of_date:"2026-12-03",sector_level:2,availability:"partial",sectors:[{sector_name:"A",availability:"partial",quality_reasons:["limited"]}],candidates:[{sector_name:"A",etf_code:"510300.SH",etf_name:null,candidate_score:null,candidate_status:null,availability:"partial"}]})})));
    const data=await fetchResearchSection("etf",{asOfDate:"2026-12-03",level:2});
    expect(data.rows[0].etf_code).toBe("510300.SH"); expect(data.sectors[0].quality_reasons).toEqual(["limited"]);
  });
  it("HTTP失败和格式异常不可冒充空结果",async()=>{
    vi.stubGlobal("fetch",vi.fn(async()=>({ok:false})));
    await expect(fetchResearchSection("etf",{asOfDate:"2026-12-03",level:2})).rejects.toThrow();
    vi.stubGlobal("fetch",vi.fn(async()=>({ok:true,json:async()=>({availability:"available"})})));
    await expect(fetchResearchSection("stock",{asOfDate:"2026-12-03",level:2})).rejects.toThrow();
  });
  it("缺日期拒绝发请求，C13早退允许没有 counts",async()=>{
    const f=vi.fn(async()=>({ok:true,json:async()=>({as_of_date:"2026-12-03",sector_level:2,availability:"not_available",candidates:[],quality_reasons:["medium_or_short_snapshot_unavailable"]})})); vi.stubGlobal("fetch",f);
    await expect(fetchResearchSection("stock",{asOfDate:"",level:2})).rejects.toThrow(); expect(f).not.toHaveBeenCalled();
    expect((await fetchResearchSection("stock",{asOfDate:"2026-12-03",level:2})).qualityReasons).toEqual(["medium_or_short_snapshot_unavailable"]);
  });
  it("可访问超过旧限制数量的候选",async()=>{
    const candidates=Array.from({length:30},(_,i)=>({sector_name:"A",stock_code:`${i}`.padStart(6,"0")+".SZ",availability:"partial"}));
    vi.stubGlobal("fetch",vi.fn(async()=>({ok:true,json:async()=>({as_of_date:"2026-12-03",sector_level:2,availability:"partial",candidates})})));
    expect((await fetchResearchSection("stock",{asOfDate:"2026-12-03",level:2})).rows).toHaveLength(30);
  });
});


it("抽屉使用响应中的真实股票和 ETF 身份，查询键隔离日期",()=>{
  const base={sector_name:"A",availability:"partial" as const};
  expect(marketSelection("stock",{...base,stock_code:"600410.SH"},[])).toEqual({entity:"stock",code:"600410.SH"});
  expect(marketSelection("etf",{...base,etf_code:"510300.SH"},[])).toEqual({entity:"etf",code:"510300.SH"});
  expect(marketSelection("sector",base,[])).toBeNull();
  expect(researchQueryKey("stock",{asOfDate:"2026-12-01",level:2})).not.toEqual(researchQueryKey("stock",{asOfDate:"2026-12-03",level:2}));
});

it("一个区块失败时其他区块仍能独立渲染", async()=>{
  const React=await import("react");
  const {renderToStaticMarkup}=await import("react-dom/server");
  const {QueryClient,QueryClientProvider}=await import("@tanstack/react-query");
  const {SectorResearchCockpit}=await import("./SectorResearchCockpit");
  const client=new QueryClient({defaultOptions:{queries:{retry:false,retryOnMount:false}}});
  const sel={asOfDate:"2026-12-03",level:2};
  client.setQueryData(researchQueryKey("sector",sel),{availability:"available",rows:[{sector_name:"A",availability:"available",candidate_status:"trend"}],qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  client.setQueryData(researchQueryKey("stock",sel),{availability:"partial",rows:[{sector_name:"A",stock_code:"600410.SH",availability:"partial"}],qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  const failed=client.getQueryCache().build(client,{queryKey:researchQueryKey("etf",sel)});
  failed.setState({...failed.state,status:"error",fetchStatus:"idle",error:new Error("unavailable")});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,{asOfDate:sel.asOfDate,level:sel.level})));
  expect(html).toContain("数据读取失败"); expect(html).toContain("600410.SH"); expect(html).toContain("部分可用"); expect(html).toContain("trend");
});

it("旧日期慢响应不会覆盖新日期缓存",async()=>{
  const {QueryClient}=await import("@tanstack/react-query");
  const client=new QueryClient();
  let completeOld:(value:string)=>void=()=>{};
  const oldKey=researchQueryKey("stock",{asOfDate:"2026-12-01",level:2});
  const newKey=researchQueryKey("stock",{asOfDate:"2026-12-03",level:2});
  const old=client.fetchQuery({queryKey:oldKey,queryFn:()=>new Promise<string>(resolve=>{completeOld=resolve})});
  await client.fetchQuery({queryKey:newKey,queryFn:async()=>"new"});
  completeOld("old"); await old;
  expect(client.getQueryData(newKey)).toBe("new"); expect(client.getQueryData(oldKey)).toBe("old");
});

it("独立页面默认最新日期并明确只读记录边界",async()=>{
  const React=await import("react");
  const {renderToStaticMarkup}=await import("react-dom/server");
  const {QueryClient,QueryClientProvider}=await import("@tanstack/react-query");
  const {ResearchCockpitPage}=await import("./ResearchCockpitPage");
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  client.setQueryData(["research-dates",2,"tushare"],{dates:["2026-12-01","2026-12-03"]});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(ResearchCockpitPage)));
  expect(html).toContain('value="2026-12-03" selected');
  expect(html).toContain("当前无可用研究记录源");
  expect(html).toContain("加入自选（不可用）");
  expect(html).toContain("记录决策（不可用）");
  expect(html).toContain("disabled");
});

it("精确行业与截面参数均原样发送，不影响缺省行为",async()=>{
  const fetcher=vi.fn(async(_url:string)=>({ok:true,json:async()=>({as_of_date:"2026-12-02",sector_level:1,availability:"available",opportunities:[]})}));
  vi.stubGlobal("fetch",fetcher);
  await fetchResearchSection("sector",{asOfDate:"2026-12-02",level:1,sectorName:"计算机"});
  const url=new URL(fetcher.mock.calls[0][0] as string);
  expect(Object.fromEntries(url.searchParams)).toEqual({as_of_date:"2026-12-02",level:"1",source_stage:"tushare",sector_name:"计算机"});
});

it("行业身份缺码、重复以及旧截面缓存不会被误用",()=>{
  expect(resolveSectorCode([{sector_name:"A",sector_code:"  "}],"A")).toBeNull();
  expect(resolveSectorCode([{sector_name:"A",sector_code:"801001.SI"},{sector_name:"A",sector_code:"801001.SI"}],"A")).toBeNull();
  expect(researchQueryKey("sector",{asOfDate:"2026-12-02",level:1,sectorName:"A"})).not.toEqual(researchQueryKey("sector",{asOfDate:"2026-12-02",level:2,sectorName:"A"}));
  expect(selectDate(["2026-12-02","2026-12-03"],"2026-12-01")).toBe("2026-12-03");
});

it("行业快照旧日期晚返回仍不能污染新日期代码",async()=>{
  const {QueryClient}=await import("@tanstack/react-query");
  const client=new QueryClient();
  let finish:(v:{sectors:{sector_name:string;sector_code:string}[]})=>void=()=>{};
  const oldKey=["research-sector-codes","2026-12-01",2,"tushare"];
  const nextKey=["research-sector-codes","2026-12-03",2,"tushare"];
  const pending=client.fetchQuery({queryKey:oldKey,queryFn:()=>new Promise<{sectors:{sector_name:string;sector_code:string}[]}>(r=>{finish=r})});
  await client.fetchQuery({queryKey:nextKey,queryFn:async()=>({sectors:[{sector_name:"A",sector_code:"801002.SI"}]})});
  finish({sectors:[{sector_name:"A",sector_code:"801001.SI"}]}); await pending;
  const current=client.getQueryData<{sectors:{sector_name:string;sector_code:string}[]}>(nextKey)!;
  expect(resolveSectorCode(current.sectors,"A")).toBe("801002.SI");
});

it("ETF 候选显示接口提供的统计关联说明",async()=>{
  const React=await import("react");
  const {renderToStaticMarkup}=await import("react-dom/server");
  const {QueryClient,QueryClientProvider}=await import("@tanstack/react-query");
  const {SectorResearchCockpit}=await import("./SectorResearchCockpit");
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  const sel={asOfDate:"2026-12-04",level:2};
  client.setQueryData(researchQueryKey("etf",sel),{availability:"partial",rows:[{sector_name:"A",etf_code:"510300.SH",availability:"partial",candidate_status:"wait_timing",feature_json:{mapping_note:"统计关联，非持仓或官方归属"}}],qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,{asOfDate:sel.asOfDate,level:sel.level})));
  expect(html).toContain("统计关联，非持仓或官方归属");
});
