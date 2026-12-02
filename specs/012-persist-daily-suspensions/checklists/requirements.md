# Specification Quality Checklist: 每日停牌事实

Created: 2026-11-26；Feature: [spec.md](../spec.md)。这是文档质量检查，不是功能测试结果。

## Content Quality

- [x] 聚焦操作者要查询、复用和更正的事实。
- [x] 不包含业务实现代码；表名/来源/兼容限制作为原料卡物理验收要求保留。
- [x] 必要故事、边界、需求、成功标准和假设齐全。
- [x] 用户输入与系统历史范围推导分开。

## Requirement Completeness

- [x] 无未解决的实质澄清项或模板占位。
- [x] 每条FR可对应验收场景。
- [x] 结果指标含具体行数、日期和失败期望。
- [x] 处理空、重复、日内、ETF、乱序、冲突和读写故障。
- [x] 范围、依赖与无基线规则明确。
- [x] 新表不替代行情、不改变扫描算法。

## Feature Readiness

- [x] 三个用户故事可用合成数据独立验证，US2/US3复用US1基座。
- [x] M02已有失败和真实运行NOT_RUN明确。
- [x] 用户批准的当前工作区文档例外有记录。
- [x] 默认离线和外部范围授权分开。

## Notes

14/14项文档检查通过；clarify未新增问题，14/14保持不变。不存在constitution文件和extensions.yml，未运行相应hooks；使用现有项目约束，不重建宪章。业务测试、MySQL、来源验证均NOT_RUN。
