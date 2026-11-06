# B02 服务与中文入口契约

## 系统装配与用户输入

现有服务签名 `scan_pattern_radar(request, *, source, securities, output_dir="outputs", input_scope="explicit_subset") -> PatternRadarResult`。request 仅 target_date 与 security_codes；其余为应用装配：source 提供 B01 `load_window(asset_type, code, target, count)`，securities 为代码到 ScanSecurity 的映射。source 不直接向供应商请求数据。

## 兼容命令

```bash
.venv/bin/python src/pattern_detection/9-形态选股雷达.py --date 2025-10-30 --stock 600000.SH --name 600000.SH=合成股票 --sqlite /tmp/明确准备好的测试库.sqlite --output-dir /tmp/雷达输出
```

`--stock`/`--etf` 可重复，不能把同一代码指定为两类；省略代码只取 B01 已准备的本地范围，input_scope 为 local_universe。省略日期取本地已发布行情的最大日期；历史锚点不兼容的窗口仍跳过。名称来自本地有可用观察证据的资料或 `--name CODE=NAME`，缺失时单列原因。缺少准备数据不伪装全市场扫描。

退出：存在实际扫描结果为 0（无候选也可为 0）；无可计算证券、依赖/数据库/导出故障为非 0；参数错误按 argparse 返回 2。说明候选/实际扫描/跳过数、范围、目标日和当次路径，不回显配置值。

## 展示与 CSV

按股票、ETF/基金分别展示双重共振、仅底背离、仅看涨形态；共振按形态数再量比降序，单一信号按量比降序且只显示前 30 条，统计计全部命中。显示价格、涨跌幅、量比、形态、背离价格/DIF或间距等旧字段；无需复制旧界面空格、耗时文本。

CSV 文件：`候选池_股票_YYYY-MM-DD.csv`、`候选池_ETF基金_YYYY-MM-DD.csv`，UTF-8 BOM。列为：信号等级、代码、名称、类型、收盘价、涨跌幅%、量比、K线形态、MACD、背离前价、背离近价、背离前MACD、背离近MACD、背离间距日。非空类别才写；不生成空文件，不误报已有历史文件为本次输出。

`scanned_count` 是实际计算的有限范围数，不是市场覆盖率。读取/导出失败不反向修改 B01 数据。
