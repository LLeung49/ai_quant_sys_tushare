import { describe, expect, it } from 'vitest';
import { buildMacdPoolOption } from './macdPoolOption';

describe('MACD pool chart', () => {
  it('only draws a trajectory when at least two real points are valid', () => {
    const single = buildMacdPoolOption([], {stock_code:'510300.SH',points:[{as_of_date:'2026-12-03',er:.5,adx:20}]});
    expect(single.series).toHaveLength(1);
    const pair = buildMacdPoolOption([], {stock_code:'510300.SH',points:[{as_of_date:'2026-12-02',er:.4,adx:18},{as_of_date:'2026-12-03',er:.5,adx:20}]});
    expect(pair.series).toHaveLength(2);
  });
});
