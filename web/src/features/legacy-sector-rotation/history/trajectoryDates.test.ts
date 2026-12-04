import {describe,expect,it} from "vitest";
import {trajectoryDates} from "./trajectoryDates";
describe("历史轨迹日期",()=>{
  it("以实际交易日保留没有快照的中间缺口",()=>{
    expect(trajectoryDates(["2026-11-19","2026-11-20","2026-11-23","2026-12-01"],"2026-11-19","2026-12-01",20)).toEqual(["2026-11-19","2026-11-20","2026-11-23","2026-12-01"]);
  });
  it("交易日期不可用时不把不连续快照连线",()=>{
    expect(trajectoryDates(undefined,"2026-11-19","2026-12-01",20)).toEqual(["2026-12-01"]);
  });
});
