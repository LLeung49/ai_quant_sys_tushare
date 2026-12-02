import {LIFECYCLE_LABELS} from "./meta";
export const lifecycleLabel=(state:string|null)=>state?LIFECYCLE_LABELS[state]??state:"数据不足";
