import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {describe,it,expect,vi} from 'vitest';
vi.mock('klinecharts',()=>({dispose:vi.fn(),init:vi.fn(),getSupportedIndicators:()=>[],registerIndicator:vi.fn()}));
import {MarketDrawer} from './MarketDrawer';

describe('行情标的身份',()=>{
  it('使用真实名称和代码作为标题',()=>{
    const html=renderToStaticMarkup(<MarketDrawer date="2026-12-08" level={2} source="tushare" initialCode="600410.SH" initialEntity="stock" initialName="华胜天成" onClose={()=>{}}/>);
    expect(html).toContain('华胜天成');
    expect(html).toContain('600410.SH');
  });
  it('缺少名称时保留真实代码',()=>{
    const html=renderToStaticMarkup(<MarketDrawer date="2026-12-08" level={2} source="tushare" initialCode="510300.SH" initialEntity="etf" onClose={()=>{}}/>);
    expect(html).toContain('510300.SH');
  });
});

it('股票和 ETF 行情复用板块图暗色主题',async()=>{
  const {marketKlineStyles}=await import('./MarketDrawer');
  const {buildKlineStyles}=await import('../legacy-sector-rotation/kline/klinechartRuntime');
  expect(marketKlineStyles()).toEqual(buildKlineStyles('expanded'));
});
