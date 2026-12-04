import {describe,expect,it} from "vitest";
import {addTrajectorySector} from "./constants";
import {buildTrajectoryOption} from "./trajectoryOption";

describe("行业轨迹边界",()=>{
  it("最多保留五个行业，重复及第六个选择不加入",()=>{
    let names:string[]=[];
    for (const name of ["A","B","C","D","E","F","A"]) names=addTrajectorySector(names,name);
    expect(names).toEqual(["A","B","C","D","E"]);
  });
  it("任意坐标缺失保留断点，不跨缺失日连线",()=>{
    const option=buildTrajectoryOption([{sector_name:"A",points:[
      {as_of_date:"2026-11-19",velocity_score:0.2,acceleration_score:0.1},
      {as_of_date:"2026-11-20",velocity_score:null,acceleration_score:null},
      {as_of_date:"2026-12-01",velocity_score:0.3,acceleration_score:0.2},
    ]}]);
    expect(option.series[0].connectNulls).toBe(false);
    expect(option.series[0].data[1]).toBeNull();
  });
});
