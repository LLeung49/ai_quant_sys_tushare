-- Run only on the user's newly installed local MySQL server.
-- Intentionally fails if the project schema already exists; never targets an old database.
CREATE DATABASE ai_quant_sys_tushare_dev
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
