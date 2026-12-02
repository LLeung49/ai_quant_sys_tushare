# C02 一次性迁移代码清理方案

适用范围：C02 以 2026-11-30 的用户实用覆盖标准阶段收口后，整理代码；本文件是方案，尚未执行删除、提交或合并。

1. **一次性脚本**：审阅并移除 `scripts/c02_m04_batch_recovery/` 中的历史预演、逐股/逐轮写入、恢复、专项扫描与一次性测试启动脚本。目录内脚本相互引用，先整体检查生产代码和其他可执行入口的引用；不把某个脚本仍在报告中被引用误认为生产依赖。保留报告和 `outputs/` 中已产生的证据，不删除行情数据、环境配置或用户文件。
2. **一次性测试**：与脚本一起移除只验证这些一次性试点、恢复和执行器的 `tests/data_ingestion/test_c02_*` 及相应 `tests/integration/test_c02_*` 测试；逐文件检查，不能按通配符直接删除，因为有些同名前缀测试可能仍覆盖日常入口、停牌或事务。混合测试文件中仅移除对应试点用例。
3. **主代码恢复逻辑**：`market_update.py` 末尾 `_run_stock_recovery_batch`、`_recover_stock_ratio_one`、`_preview_stock_recovery_one`、`_RecoveryScopedTransport`、`_run_stock_recovery_round`、`_RecoveryRoundBudget` 的调用目前只发现于上述恢复脚本和对应测试，列为优先删除候选；删除前再次全仓查引用。不要误删日常路径使用的 `_stock_raw_overlap_amount`、`_prepare_stock_ratio_history`、`_collect_stock_ratio_candidate` 或 `_ratio_daily_candidate`。
4. **保留核心契约**：保留现有日更入口、共享限速和重试、统一复权计算、原金额兼容、三轨原子写入、停牌事实表，以及覆盖这些能力的常规单元测试和必要存取测试。六只股票、六只 ETF 及 BJ 不为本次清理新增特例。
5. **验证与证据**：先确认待删文件和引用清单，再一次性实施清理；运行完整离线回归与格式/静态检查，必要时使用已配置的隔离测试库核对事务。报告实际保留/删除数和风险；不运行新的全市场重刷，不自动提交或合并。

阶段收口的三轨证据限定为目标日三轨证券集合一致，不宣称每个证券五年所有历史日期都已逐条证明一致。清理后推进 C04 统一口径及三个 Web 标签迁移，C04 现有不匹配保护在另行改造前保留。

## 2026-12-02 实施结果

移除目录中 53 个 Python 脚本、41 个只针对一次性脚本/试点的测试文件，以及 `market_update.py` 中 6 个一次性恢复定义；从混合日更测试中只移除 14 个对应恢复用例。保留核心日更、限流、三轨存取、统一复权、停牌实现及相应常规测试；报告和 outputs 均未清理。全仓 Python 源码及测试未发现指向被移除恢复目录/定义的引用。

离线回归 `682 passed, 56 deselected, 1 warning`；清理改动文件 Ruff 检查通过，`git diff --check` 通过。全仓 `ruff check .` 报 15 个问题，来自未在本次修改的 `scripts/c02_finish_pipeline.py`、`scripts/c02_full_market_backfill.py` 和 `src/morning_conference/sector_rotation/sector_index_builder.py`；未为通过检查而擅改这些文件。未连接数据库或来源，未全市场重跑，未提交/合并。
