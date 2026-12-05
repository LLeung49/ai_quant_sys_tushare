# C11 验证计划（NOT_RUN）

1. 用 `.venv/bin/pytest -q tests/morning_conference/test_sector_opportunity.py tests/api/test_sector_opportunity_api.py` 运行固定旧纯函数与新实现的同输入对照及 API/质量测试；默认 mock，断言无写 SQL 和外部网络。
2. 运行 `.venv/bin/pytest -q` 完整离线回归；写入报告实际命令和结果。
3. 使用正式项目库的**只读连接/只读事务**，对 2026-12-01 至 12-03、一级和二级的 C07/C08 成功快照逐日检查来源和模型，调用只读 API 比对返回的实体数、质量及来源；不创建表、不运行生成器、不写日志、不访问网络来源。
4. 缺输入或质量不足则标记 partial/not_available 并记录，不能以旧历史或 fixture 代替。示例样本与检查数量记录至 `docs/reports/C11-sector-opportunities-acceptance.md`。
