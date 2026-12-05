# C10 数据模型

完整字段、类型和索引以已审阅 `docs/raw-materials/c10-restore-macd-pool.md` 第 7 节目标 DDL 为准，实施文件为 `sql/007_macd_pool.mysql.sql`。

- **每日候选池 `sector_rotation_macd_pool`**：`as_of_date DATE NOT NULL`、`sector_level TINYINT NOT NULL`、`model_version VARCHAR(32) NOT NULL`、`run_id CHAR(36) NOT NULL`、`entity_type VARCHAR(16) NOT NULL DEFAULT 'stock'`、`stock_code VARCHAR(50) NOT NULL`；上述日期/层级/模型/实体类型/代码唯一。`stock_name`、`sector_1`、`sector_2` 均 `VARCHAR(128) NULL`，`close DECIMAL(20,6) NULL`，其余旧指标字段与原料卡 DDL 相同。新增结果只生成 `etf`、`sector_l1`、`sector_l2`。
- **全实体每日指标 `sector_rotation_macd_entity_daily`**：与候选池同身份键及名称、价格、指标；`is_triggered TINYINT(1) NOT NULL DEFAULT 0`，不含候选池专有三个兼容字段。保留未触发实体以形成轨迹。
- **已有 `sector_rotation_run_log`**：复用 `run_id`、日期、层级、模型、来源和 `status`；成功与两张表同事务，不改变已有中短期语义。可用日期要求存在关联成功日志的全实体行。
- **输入**：本地 ETF qfq 已校验来源/锚点及目标日，行业日线含来源、coverage 和可空量；历史不晚于目标日，缺失不补零。可供计算实体与跳过原因均纳入运行质量摘要，字段是否已有足够表达能力由实现前核对，不增加不必要表。
- **状态**：准备 → 校验 → 同事务替换/成功；任何异常回滚，保留之前的成功结果。有效实体非空而无触发是成功空池，全实体为空不成功。不同来源的同唯一键严禁覆盖。
