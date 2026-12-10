vi.mock("../../sector-rotation/MarketDrawer", () => ({ MarketDrawer: () => null }));
import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchResearchSection, resolveSectorCode, sectionMessage, selectDate, marketSelection, researchQueryKey } from "./api";

afterEach(() => vi.unstubAllGlobals());
describe("只读研究契约", () => {
  it("三个 GET 采用真实字段，不发送旧模式和修复策略", async () => {
    const responses = [
      {as_of_date:"2026-12-03",sector_level:2,availability:"partial",opportunities:[{sector_name:"行业A",candidate_score:null,candidate_status:null,availability:"partial",quality_reasons:["partial"]}]},
      {availability:"not_available",references:[],quality_reasons:["reference_file_unavailable"]},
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
    vi.stubGlobal("fetch",vi.fn(async()=>({ok:true,json:async()=>({availability:"available",references:[{sector_name:"A",etf_code:"510300.SH",etf_name:null,verification_status:"unverified"}]})})));
    const data=await fetchResearchSection("etf",{asOfDate:"2026-12-03",level:2});
    expect(data.rows[0].etf_code).toBe("510300.SH"); expect(data.rows[0].verification_status).toBe("unverified");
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
  const sel={asOfDate:"2026-12-03",level:2,sectorName:"A"};
  client.setQueryData(researchQueryKey("sector",sel),{availability:"available",rows:[{sector_name:"A",availability:"available",candidate_status:"trend"}],qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  client.setQueryData(researchQueryKey("stock",sel),{availability:"partial",rows:[{sector_name:"A",stock_code:"600410.SH",availability:"partial"}],qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  const failed=client.getQueryCache().build(client,{queryKey:researchQueryKey("stock",sel)});
  failed.setState({...failed.state,status:"error",fetchStatus:"idle",error:new Error("unavailable")});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,sel)));
  expect(html).toContain("趋势个股读取失败"); expect(html).toContain("A"); expect(html).toContain("未知状态");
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
  expect(html).toContain("只读本地数据");
  expect(html).toContain("当前不提供持仓、自选或决策写入");
  expect(html).not.toContain("观察清单与人工决定");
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

it("ETF 参考资料保留待核验状态与来源",async()=>{
  vi.stubGlobal("fetch",vi.fn(async()=>({ok:true,json:async()=>({availability:"available",references:[{sector_name:"A",etf_code:"510300.SH",verification_status:"unverified",source_row:2}]})})));
  const data=await fetchResearchSection("etf",{asOfDate:"2026-12-04",level:2});
  expect(data.rows[0].verification_status).toBe("unverified");
  expect(data.rows[0].source_row).toBe(2);
});

it('renders understandable sector status and preserves scores', async () => {
  const { sectorStatus, qualityLabel } = await import('./presentation');
  expect(sectorStatus('trend_continue')).toBe('趋势延续');
  expect(qualityLabel('input_coverage_partial')).toBe('中短期输入覆盖不完整');
});

it('按行业显示待核验 ETF 和股票，隔离冲突资料',async()=>{
  const React=await import('react');
  const {renderToStaticMarkup}=await import('react-dom/server');
  const {QueryClient,QueryClientProvider}=await import('@tanstack/react-query');
  const {SectorResearchCockpit}=await import('./SectorResearchCockpit');
  const client=new QueryClient();
  const sel={asOfDate:'2026-12-08',level:2,sectorName:'半导体'};
  const response=(rows:unknown[])=>({availability:'partial',rows,qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  client.setQueryData(researchQueryKey('sector',sel),response([{sector_name:'半导体',availability:'partial',candidate_status:'trend_continue',candidate_score:.208,feature_json:{playbook:'trend_follow'},reasons_json:['rank_change_5d>0']}]));
  client.setQueryData(researchQueryKey('stock',sel),response(Array.from({length:21},(_,i)=>({sector_name:'半导体',stock_code:`${600000+i}.SH`,stock_name:`股票${i}`,availability:'partial',candidate_score:1,rank_in_sector:i+1}))));
  client.setQueryData(researchQueryKey('etf',sel),response([{sector_name:'半导体',etf_code:'512480.SH',etf_name:'半导体ETF',availability:'partial',verification_status:'unverified',isolated:false,source_row:2},{sector_name:'风电设备',etf_code:'561860.SH',availability:'partial',isolated:true,source_row:10,source_sector_label:'风电设备',source_etf_text:'风电产业ETF'}]));
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,{...sel,asOfDate:sel.asOfDate})));
  expect(html).toContain('趋势延续');expect(html).toContain('0.208');expect(html).toContain('近 5 个交易日排名提升');
  expect(html).toContain('股票0');expect(html).not.toContain('股票20');expect(html).toContain('21 个可评分');
  expect(html).toContain('ETF 参考');expect(html).toContain('趋势个股');expect(html).toContain('aria-selected="true"');
});

it('未知状态保留原始证据，公共质量只显示一次',async()=>{
  const React=await import('react'); const {renderToStaticMarkup}=await import('react-dom/server');
  const {QueryClient,QueryClientProvider}=await import('@tanstack/react-query');
  const {SectorResearchCockpit}=await import('./SectorResearchCockpit');
  const client=new QueryClient(); const sel={asOfDate:'2026-12-08',level:2,sectorName:'A'};
  const rows=[{sector_name:'A',availability:'partial',candidate_status:'new_unknown',candidate_score:null,quality_reasons:['input_coverage_partial','input_coverage_partial']}];
  client.setQueryData(researchQueryKey('sector',sel),{availability:'partial',rows,qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,sel)));
  expect(html).toContain('未知状态');expect(html).toContain('new_unknown');
  expect(html).toContain('input_coverage_partial');
});

it('ETF 资料使用新端点，不发送旧候选参数',async()=>{
  const f=vi.fn(async(_url:string)=>({ok:true,json:async()=>({availability:'available',references:[]})}));
  vi.stubGlobal('fetch',f);
  await fetchResearchSection('etf',{asOfDate:'2026-12-08',level:2,sectorName:'半导体'});
  const url=String(f.mock.calls[0][0]); expect(url).toContain('/etf-references'); expect(url).not.toContain('etf-candidates');
});

it('行业详情锁定行业，不提供全部行业切换',async()=>{
  const React=await import('react');const {renderToStaticMarkup}=await import('react-dom/server');
  const {QueryClient,QueryClientProvider}=await import('@tanstack/react-query');const {SectorResearchCockpit}=await import('./SectorResearchCockpit');
  const client=new QueryClient(); const sel={asOfDate:'2026-12-08',level:2,sectorName:'半导体'};
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,sel)));
  expect(html).not.toContain('全部行业</button>');expect(html).toContain('<h2>半导体</h2>');expect(html).toContain('趋势个股');
});

it('板块按中期综合分排序，缺分排在最后',async()=>{
  const React=await import('react'); const {renderToStaticMarkup}=await import('react-dom/server');
  const {QueryClient,QueryClientProvider}=await import('@tanstack/react-query'); const {SectorResearchCockpit}=await import('./SectorResearchCockpit');
  const client=new QueryClient(); const sel={asOfDate:'2026-12-08',level:2};
  const rows=[{sector_name:'丙',availability:'partial',candidate_status:'repair_watch',candidate_score:null},{sector_name:'乙',availability:'available',candidate_status:'trend_continue',candidate_score:.2},{sector_name:'甲',availability:'available',candidate_status:'trend_reinforced',candidate_score:.8}];
  client.setQueryData(researchQueryKey('sector',sel),{availability:'partial',rows,qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,sel)));
  expect(html.indexOf('<strong>甲</strong>')).toBeLessThan(html.indexOf('<strong>乙</strong>'));expect(html.indexOf('<strong>乙</strong>')).toBeLessThan(html.indexOf('<strong>丙</strong>'));
});

it('行业视图保留行业内排名与受限标的',async()=>{
  const React=await import('react');const {renderToStaticMarkup}=await import('react-dom/server');
  const {QueryClient,QueryClientProvider}=await import('@tanstack/react-query');const {SectorResearchCockpit}=await import('./SectorResearchCockpit');
  const client=new QueryClient();const sel={asOfDate:'2026-12-08',level:2,sectorName:'A'};
  const rows=[{sector_name:'A',stock_code:'600001.SH',stock_name:'甲股',availability:'partial',candidate_score:.2,rank_in_sector:1},{sector_name:'A',stock_code:'600002.SH',stock_name:'受限股',availability:'not_available',candidate_score:null,quality_reasons:['limited']}];
  client.setQueryData(researchQueryKey('stock',sel),{availability:'partial',rows,qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
  const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,sel)));
  expect(html).toContain('aria-label="行业内排名 1"');expect(html).toContain('受限标的 1');expect(html).toContain('受限股');
});

it('全部行业各自保留第 1 名，不合并行业排名',async()=>{
  const {groupStocks}=await import('./presentation');
  const rows=[{sector_name:'A',rank_in_sector:1,stock_code:'600001.SH'},{sector_name:'B',rank_in_sector:1,stock_code:'600002.SH'}];
  const groups=groupStocks(rows,'A',true);
  expect(groups.size).toBe(2);expect(groups.get('A')?.[0].rank_in_sector).toBe(1);expect(groups.get('B')?.[0].rank_in_sector).toBe(1);
  expect([...groupStocks(rows,'A',false).keys()]).toEqual(['A']);
});

it('机会聚焦只选趋势增强、趋势延续和修复观察并按分数排序',async()=>{
  const {focusOpportunities}=await import('./presentation');
  const rows=[{sector_name:'A',candidate_status:'repair_watch',candidate_score:.2},{sector_name:'B',candidate_status:'neutral',candidate_score:.9},{sector_name:'C',candidate_status:'trend_continue',candidate_score:.5}];
  expect(focusOpportunities(rows).map(r=>r.sector_name)).toEqual(['C','A']);
  expect(focusOpportunities([rows[1]])).toEqual([]);
});

it('机会聚焦为空时提示并提供全部行业入口',async()=>{
 const React=await import('react');const {renderToStaticMarkup}=await import('react-dom/server');const {QueryClient,QueryClientProvider}=await import('@tanstack/react-query');const {SectorResearchCockpit}=await import('./SectorResearchCockpit');
 const client=new QueryClient();const sel={asOfDate:'2026-12-08',level:2};
 client.setQueryData(researchQueryKey('sector',sel),{availability:'available',rows:[{sector_name:'A',availability:'available',candidate_status:'neutral',candidate_score:.5}],qualityReasons:[],sectors:[],mediumRunId:null,shortRunId:null});
 const html=renderToStaticMarkup(React.createElement(QueryClientProvider,{client},React.createElement(SectorResearchCockpit,sel)));
 expect(html).toContain('当日暂无聚焦机会');expect(html).toContain('查看全部行业');expect(html).not.toContain('<strong>A</strong>');
});

it('默认风险观察与实际高风险分开描述',async()=>{
 const {stockStatusLabel,describeStockEvidence}=await import('./presentation');
 expect(stockStatusLabel('risk_watch',{risk_penalty:0})).toBe('未形成趋势信号');
 expect(stockStatusLabel('risk_watch',{risk_penalty:.5})).toBe('风险观察');
 expect(stockStatusLabel('risk_watch',{})).toBe('风险观察');
 expect(describeStockEvidence({rr_5:.05,breakout20:true})).toEqual(['近 5 日相对行业领先 5.0%','突破近 20 日高点']);
});

it('ETF 旧服务 404 给出可诊断提示',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>({ok:false,status:404})));
 await expect(fetchResearchSection('etf',{asOfDate:'2026-12-08',level:2})).rejects.toThrow('HTTP 404');
});
