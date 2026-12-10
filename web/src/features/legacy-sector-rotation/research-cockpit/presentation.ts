const states: Record<string,string> = {trend_reinforced:'趋势增强',trend_continue:'趋势延续',trend_conflict:'短期冲突',recovery_early:'早期修复',recovery_confirming:'修复确认中',recovery_confirmed:'修复确认',repair_watch:'修复观察',cooling_watch:'降温观察',risk_reduce:'风险收缩',avoid:'回避',neutral:'中性观察',hot_leader:'强势领涨',trend_leader:'趋势领涨',trend_pullback:'趋势回撤',risk_watch:'风险观察'};
const qualities: Record<string,string> = {input_coverage_partial:'中短期输入覆盖不完整',local_metadata_and_historical_observation_limited:'本地资料与历史观察证据有限',sector_opportunity_unavailable:'行业机会不可用',no_eligible_prices_or_history:'无合格行情或历史不足',rank_change_5d: '近五日排名变化', 'phase_confidence>=0.60':'阶段置信度达到规则阈值','participation_score>0':'行业参与度为正','short_term_direction=positive':'短期方向向好','short_term_direction=negative':'短期方向偏弱','short_term_direction=mixed':'短期方向分歧','short_term_conflict':'短期与中期信号冲突',hot_leader_unavailable:'领涨信息证据不足',breakout20:'突破20日高点',breakout60:'突破60日高点',strong_pullback:'趋势回撤',ma_stack:'均线多头排列'};
export function sectorStatus(value?: string|null) {return value && states[value] || '未知状态';}
export function qualityLabel(value: string) {return qualities[value] ?? (value==='rank_change_5d>0'?'近 5 个交易日排名提升（满足规则条件）':value.startsWith('alpha_strength=')?`相对强度 ${value.slice(15)}`:'其他数据限制');}

export function playbookLabel(value: unknown): string { const labels:Record<string,string>={trend_follow:'趋势跟随方向观察',repair_probe:'修复方向观察',early_repair:'关注早期修复',hold_only:'持有观察',risk_reduce:'关注风险收缩',avoid:'回避',observe:'继续观察'}; return typeof value==='string' ? labels[value]??'观察方式未知' : '观察方式未知'; }

export function groupStocks<T extends {sector_name:string}>(rows:T[], sector:string, all:boolean):Map<string,T[]> {
  const groups=new Map<string,T[]>();
  for(const row of rows){if(!all&&row.sector_name!==sector)continue;const group=groups.get(row.sector_name)??[];group.push(row);groups.set(row.sector_name,group)}
  return groups;
}

export function focusOpportunities<T extends {sector_name:string;candidate_status?:string|null;candidate_score?:number|null}>(rows:T[]):T[] {
  const allowed=new Set(['trend_reinforced','trend_continue','repair_watch']);
  return rows.filter(r=>!!r.candidate_status&&allowed.has(r.candidate_status)).sort((a,b)=>(b.candidate_score??-Infinity)-(a.candidate_score??-Infinity)||a.sector_name.localeCompare(b.sector_name));
}

export function describeStockEvidence(features:Record<string,unknown>|undefined):string[] {
 if(!features)return ['暂无足够证据'];
 const items:string[]=[];
 const rr=features.rr_5;if(typeof rr==='number'&&Number.isFinite(rr))items.push(`近 5 日相对行业${rr>=0?'领先':'落后'} ${(Math.abs(rr)*100).toFixed(1)}%`);
 const score=features.candidate_score;if(typeof score==='number'&&Number.isFinite(score))items.push(`综合分 ${score.toFixed(3)}`);
 if(features.breakout20===true)items.push('突破近 20 日高点');if(features.breakout60===true)items.push('突破近 60 日高点');if(features.strong_pullback===true)items.push('出现趋势回撤');
 if(typeof features.risk_penalty==='number'&&Number.isFinite(features.risk_penalty))items.push(`风险惩罚 ${features.risk_penalty.toFixed(3)}`);
 if(features.hot_leader_source==='unavailable')items.push('涨停领涨证据不足');
 return items.length?items:['暂无足够证据'];
}

export function stockStatusLabel(status:string|null|undefined, features:Record<string,unknown>|undefined):string {
 if(status==='risk_watch' && typeof features?.risk_penalty==='number' && Number.isFinite(features.risk_penalty) && features.risk_penalty<=0.4)return '未形成趋势信号';
 return sectorStatus(status);
}
