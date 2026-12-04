import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchSectorKline } from "./kline/sectorKlineApi";
import { fetchShortTermAvailableDates } from "./short_term/api";

afterEach(() => vi.unstubAllGlobals());
describe("旧前端与本地只读接口", () => {
  it("按行业名称映射当前快照代码，保留真实来源和部分数据提示", async () => {
    const fetchMock = vi.fn(async (input: string | URL | Request) => {
      const url = String(input);
      const body = url.includes("/snapshot?")
        ? { sectors: [{ sector_name: "种植业", sector_code: "801016.SI" }] }
        : { requested_end_date: "2026-12-01", actual_end_date: "2026-12-01", bars: [{trade_date:"2026-12-01",timestamp:1796054400000,open:100,high:102,low:99,close:101,volume:100,amount:1000}], waves: [], meta: {source:"tushare_sw_daily_v1",price_basis:"industry_index",skipped:0,availability:"partial",notes:["历史成员时点未知"]} };
      return new Response(JSON.stringify(body), {status:200,headers:{"Content-Type":"application/json"}});
    });
    vi.stubGlobal("fetch", fetchMock);
    const result = await fetchSectorKline("种植业", 2, "2026-12-01");
    expect(String(fetchMock.mock.calls[1][0])).toContain("code=801016.SI");
    expect(result.price_basis).toBe("industry_index");
    expect(result.meta.source).toBe("tushare_sw_daily_v1");
    expect(result.meta.notes).toContain("历史成员时点未知");
  });
  it("短期日期请求使用当前 PIT 模型版本", async () => {
    const fetchMock = vi.fn(async (_input: string | URL | Request) => new Response(JSON.stringify({dates:["2026-12-01"]}), {status:200}));
    vi.stubGlobal("fetch", fetchMock);
    const result = await fetchShortTermAvailableDates(2);
    expect(result.dates).toEqual(["2026-12-01"]);
    expect(String(fetchMock.mock.calls[0][0])).toContain("model_version=v2_short_term_pit_v1");
  });
});
