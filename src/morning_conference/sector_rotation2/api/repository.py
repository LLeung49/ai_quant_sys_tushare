"""Parameterized reads for succeeded medium-term snapshots."""

from data_ingestion.db_config import execute_query
from ..data_loader import _require_source_database


class SectorRotationRepository:
    def wave_inputs(self, code, level, start, end):
        column = "l1_code" if level == 1 else "l2_code"
        members = list(
            execute_query(
                f"SELECT stock_code,in_date,out_date,source_observed_at FROM trade_sw_member_history WHERE classification_version=%s AND {column}=%s AND in_date<=%s AND (out_date IS NULL OR out_date>%s)",
                ("SW2021", code, end, start),
            )
        )
        prices = list(
            execute_query(
                f"SELECT p.stock_code,s.stock_name,p.trade_date,p.close_price AS close,p.adjustment_asof,p.rebuild_source,p.rebuild_validation_status FROM trade_stock_daily_qfq p LEFT JOIN trade_stock_status s ON s.stock_code=p.stock_code WHERE p.trade_date IN (%s,%s) AND p.stock_code IN (SELECT m.stock_code FROM trade_sw_member_history m WHERE m.classification_version=%s AND m.{column}=%s AND m.in_date<=%s AND (m.out_date IS NULL OR m.out_date>%s))",
                (start, end, "SW2021", code, end, start),
            )
        )
        return members, prices

    def market_bars(self, entity, code, end, level, source):
        _require_source_database(source)
        if entity == "sector":
            source_name = (
                "tushare_sw_daily_v1"
                if source == "tushare"
                else "akshare_legacy_equal_weight_v1"
            )
            return list(
                execute_query(
                    "SELECT trade_date,open_idx AS open,high_idx AS high,low_idx AS low,close_idx AS close,total_volume AS volume,total_amount AS amount,data_source,coverage_status FROM trade_sector_daily WHERE sector_code=%s AND sector_level=%s AND data_source=%s AND trade_date<=%s ORDER BY trade_date DESC LIMIT 350",
                    (code, level, source_name, end),
                )
            )
        return list(
            execute_query(
                "SELECT trade_date,open_price AS open,high_price AS high,low_price AS low,close_price AS close,volume,amount,rebuild_source,adjustment_asof,rebuild_validation_status FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date<=%s ORDER BY trade_date DESC LIMIT 350",
                (code, end),
            )
        )

    def available_dates(self, level, version, source):
        rows = execute_query(
            "SELECT DISTINCT r.as_of_date FROM sector_rotation_run_log r JOIN sector_rotation_sector_daily_snapshot s ON s.run_id=r.run_id WHERE r.status=%s AND r.sector_level=%s AND r.model_version=%s AND r.source_stage=%s ORDER BY r.as_of_date DESC",
            ("succeeded", level, version, source),
        )
        return [str(row["as_of_date"]) for row in rows]

    def calendar(self, level, version, source, start, end):
        trade = execute_query(
            "SELECT DISTINCT trade_date FROM trade_sector_daily WHERE sector_level=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
            (level, start, end),
        )
        snapshots = execute_query(
            "SELECT DISTINCT r.as_of_date FROM sector_rotation_run_log r JOIN sector_rotation_sector_daily_snapshot s ON s.run_id=r.run_id WHERE r.status=%s AND r.sector_level=%s AND r.model_version=%s AND r.source_stage=%s AND r.as_of_date BETWEEN %s AND %s ORDER BY r.as_of_date",
            ("succeeded", level, version, source, start, end),
        )
        return [str(r["trade_date"]) for r in trade], [
            str(r["as_of_date"]) for r in snapshots
        ]

    def snapshot(self, target, level, version, source):
        return list(
            execute_query(
                "SELECT s.*, (SELECT d.sector_code FROM trade_sector_daily d WHERE d.sector_name=s.sector_name AND d.sector_level=s.sector_level AND d.trade_date=s.as_of_date AND d.data_source=CASE WHEN s.source_stage='tushare' THEN 'tushare_sw_daily_v1' ELSE 'akshare_legacy_equal_weight_v1' END LIMIT 1) AS sector_code FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.composite_rank IS NULL,s.composite_rank,s.sector_name",
                ("succeeded", target, level, version, source),
            )
        )

    def history(self, names, start, end, level, version, source):
        if not 1 <= len(names) <= 5:
            raise ValueError("history_sector_count_invalid")
        marks = ",".join(["%s"] * len(names))
        return list(
            execute_query(
                f"SELECT s.* FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s AND s.sector_name IN ({marks}) ORDER BY s.as_of_date,s.sector_name",
                ("succeeded", start, end, level, version, source, *names),
            )
        )

    def replay(self, start, end, level, version, source):
        return list(
            execute_query(
                "SELECT s.*, (SELECT d.sector_code FROM trade_sector_daily d WHERE d.sector_name=s.sector_name AND d.sector_level=s.sector_level AND d.trade_date=s.as_of_date AND d.data_source=CASE WHEN s.source_stage='tushare' THEN 'tushare_sw_daily_v1' ELSE 'akshare_legacy_equal_weight_v1' END LIMIT 1) AS sector_code FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.as_of_date,s.composite_rank IS NULL,s.composite_rank",
                ("succeeded", start, end, level, version, source),
            )
        )


factory = SectorRotationRepository


class ShortTermRepository:
    """Only published rows attached to successful short-term runs."""

    def available_dates(self, level, version, source):
        _require_source_database(source)
        rows = execute_query(
            "SELECT DISTINCT s.as_of_date FROM sector_rotation_short_term_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.as_of_date DESC",
            ("succeeded", level, version, source),
        )
        return [str(row["as_of_date"]) for row in rows]

    def snapshot(self, target, level, version, source):
        _require_source_database(source)
        return list(
            execute_query(
                "SELECT s.*,r.source_max_trade_date,r.skipped_sector_count AS run_skipped_sector_count, (SELECT d.sector_code FROM trade_sector_daily d WHERE d.sector_name=s.sector_name AND d.sector_level=s.sector_level AND d.trade_date=s.as_of_date AND d.data_source=CASE WHEN s.source_stage='tushare' THEN 'tushare_sw_daily_v1' ELSE 'akshare_legacy_equal_weight_v1' END LIMIT 1) AS sector_code FROM sector_rotation_short_term_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.short_term_composite_rank IS NULL,s.short_term_composite_rank,s.sector_name",
                ("succeeded", target, level, version, source),
            )
        )

    def history(self, names, start, end, level, version, source):
        _require_source_database(source)
        marks = ",".join(["%s"] * len(names))
        return list(
            execute_query(
                f"SELECT s.*,r.source_max_trade_date,r.skipped_sector_count AS run_skipped_sector_count FROM sector_rotation_short_term_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s AND s.sector_name IN ({marks}) ORDER BY s.as_of_date,s.sector_name",
                ("succeeded", start, end, level, version, source, *names),
            )
        )


short_term_factory = ShortTermRepository


def _read_opportunity_inputs(cursor, target, level, source):
    short_version = "v2_short_term_pit_v1" if source == "tushare" else "v2_short_term"
    rows = []
    for table, version in (("sector_rotation_sector_daily_snapshot", "v1"), ("sector_rotation_short_term_daily_snapshot", short_version)):
        cursor.execute(
            f"SELECT s.* FROM {table} s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.sector_name",
            ("succeeded", target, level, version, source),
        )
        rows.append(list(cursor.fetchall()))
    def unique_run(items):
        ids = {str(row["run_id"]) for row in items}
        if len(ids) > 1:
            raise ValueError("inconsistent_snapshot_runs")
        return next(iter(ids), None)
    return {"medium": rows[0], "short": rows[1], "medium_run_id": unique_run(rows[0]), "short_run_id": unique_run(rows[1])}


class OpportunityRepository:
    """Read the two published snapshots in one read-only consistent transaction."""

    def read_opportunity_inputs(self, target, level, source):
        import pymysql
        from data_ingestion.db_config import get_connection
        _require_source_database(source)
        connection = get_connection()
        try:
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
                return _read_opportunity_inputs(cursor, target, level, source)
        finally:
            connection.close()


opportunity_factory = OpportunityRepository


class EtfCandidateRepository:
    """Read C11, mapping, C02 and C10 on one consistent read-only snapshot."""

    def read_etf_inputs(self, target, level, source, sector_name):
        import pymysql
        from data_ingestion.db_config import get_connection
        from ..sector_opportunities import combine_opportunities
        from ..etf_candidates import valid_mapping, _date

        _require_source_database(source)
        connection = get_connection()
        try:
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                cursor.execute('SET TRANSACTION READ ONLY')
                cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
                inputs = _read_opportunity_inputs(cursor, target, level, source)
                result = {'medium_run_id':inputs['medium_run_id'], 'short_run_id':inputs['short_run_id'],
                          'opportunities':[], 'mapping_status':None, 'mappings':[], 'prices':{}, 'macd':{}, 'etf_names':{}}
                if not inputs['medium_run_id'] or not inputs['short_run_id']:
                    result['mapping_status']='opportunity_unavailable'
                    return result
                result['opportunities'] = combine_opportunities(inputs['medium'], inputs['short'], level=level, sector_name=sector_name)['opportunities']
                cursor.execute("SELECT COLUMN_NAME FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=%s", ('trade_sector_etf_map',))
                columns = {row['COLUMN_NAME'].lower() for row in cursor.fetchall()}
                required = {'sector_level','sector_name','etf_code','mapping_type','mapping_method','effective_from','effective_to',
                            'source_as_of_date','source_provider','mapping_version','config_hash','rank_no','quality_status','failure_reason',
                            'window_start_date','window_end_date','price_as_of_date','price_source','universe_source','confidence_status',
                            'lookback_trading_days','sample_count','corr','beta','r_squared','residual_vol','sector_fit_score',
                            'exposure_weight','coverage_ratio','membership_as_of_date','constituent_as_of_date','constituent_reported_date',
                            'holdings_age_days','freshness_status','freshness_confidence','basket_source_priority','source_reference','weight_unit','membership_asof_mode'}
                if not columns:
                    try:
                        cursor.execute('SELECT 1 FROM trade_sector_etf_map LIMIT 0')
                    except pymysql.err.ProgrammingError as exc:
                        if exc.args and exc.args[0] == 1146:
                            result['mapping_status'] = 'mapping_table_missing'
                            return result
                        raise
                    result['mapping_status'] = 'mapping_schema_incompatible'
                    return result
                if not required.issubset(columns):
                    result['mapping_status']='mapping_schema_incompatible'
                    return result
                cursor.execute('SELECT * FROM trade_sector_etf_map WHERE sector_level=%s AND effective_from<=%s ORDER BY sector_name,effective_from,rank_no,etf_code', (level,target))
                mappings=list(cursor.fetchall())
                failures={}
                for row in mappings:
                    if row.get('mapping_type') in ('return_mapping_quality_failure','exposure_quality_failure'):
                        key=(row['sector_name'],row['mapping_type'])
                        failure_date=_date(row.get('effective_from'))
                        if failure_date and (key not in failures or failure_date > failures[key]):
                            failures[key]=failure_date
                seen=set()
                for row in mappings:
                    if sector_name and row.get('sector_name') != sector_name:
                        continue
                    if not valid_mapping(row,target,level):
                        continue
                    failure_type='return_mapping_quality_failure' if row['mapping_type']=='return_exposure_derived' else 'exposure_quality_failure'
                    last_failure=failures.get((row['sector_name'],failure_type))
                    if last_failure and last_failure >= _date(row['effective_from']):
                        continue
                    identity=(row['sector_name'],row['etf_code'])
                    if identity in seen:
                        raise ValueError('conflicting_etf_mapping')
                    seen.add(identity)
                    result['mappings'].append(row)
                result['mapping_status']='available' if result['mappings'] else 'mapping_unavailable'
                for code in sorted({row['etf_code'] for row in result['mappings']}):
                    cursor.execute('SELECT trade_date,close_price,amount,rebuild_source,rebuild_validation_status,adjustment_asof FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date<=%s ORDER BY trade_date DESC LIMIT 20',(code,target))
                    result['prices'][code]=list(cursor.fetchall())
                    cursor.execute("SELECT e.is_triggered,e.run_id,e.stock_name FROM sector_rotation_macd_entity_daily e JOIN sector_rotation_run_log r ON r.run_id=e.run_id AND r.as_of_date=e.as_of_date AND r.sector_level=e.sector_level AND r.model_version=e.model_version WHERE e.as_of_date=%s AND e.sector_level=%s AND e.model_version=%s AND e.entity_type='etf' AND e.stock_code=%s AND r.status='succeeded' AND r.source_stage=%s",(target,level,'macd_pool_v1',code,source))
                    macd=list(cursor.fetchall())
                    result['macd'][code]=macd[0] if len(macd)==1 else None
                    name = str(macd[0].get('stock_name') or '').strip() if len(macd)==1 else ''
                    if not name or name == code:
                        cursor.execute('SELECT stock_name FROM trade_stock_status WHERE stock_code=%s', (code,))
                        fallback = list(cursor.fetchall())
                        name = str(fallback[0].get('stock_name') or '').strip() if len(fallback)==1 else ''
                    result['etf_names'][code] = name if name and name != code else None
                return result
        finally:
            connection.close()


etf_candidate_factory = EtfCandidateRepository


class StockTrendRepository:
    """Read C11, members and bounded local market facts in a single read-only view."""

    def read_stock_inputs(self, target, level, source, sector_name):
        import pymysql
        from datetime import date, timedelta
        from data_ingestion.db_config import get_connection
        from ..sector_opportunities import combine_opportunities

        _require_source_database(source)
        target_date = date.fromisoformat(target)
        start = target_date - timedelta(days=365)
        connection = get_connection()
        try:
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                cursor.execute('SET TRANSACTION READ ONLY')
                cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
                upstream = _read_opportunity_inputs(cursor, target, level, source)
                result = {'medium_run_id':upstream['medium_run_id'], 'short_run_id':upstream['short_run_id'], 'opportunities':[], 'sectors':{}}
                if not upstream['medium_run_id'] or not upstream['short_run_id']:
                    result['quality_reasons']=['medium_or_short_snapshot_unavailable']
                    return result
                result['opportunities']=combine_opportunities(upstream['medium'],upstream['short'],level=level,sector_name=sector_name)['opportunities']
                industry_source='tushare_sw_daily_v1' if source=='tushare' else 'akshare_legacy_equal_weight_v1'
                for sector in result['opportunities']:
                    if sector['availability']=='not_available' or sector['feature_json'].get('playbook')!='trend_follow':
                        continue
                    name=sector['sector_name']
                    cursor.execute("SELECT industry_code FROM trade_sw_industry WHERE classification_version=%s AND industry_level=%s AND industry_name=%s",('SW2021',level,name))
                    codes=cursor.fetchall()
                    if len(codes)!=1:
                        result['sectors'][name]={'error':'industry_identity_unavailable'}
                        continue
                    code=codes[0]['industry_code']
                    member_col='l1_code' if level==1 else 'l2_code'
                    cursor.execute(f"SELECT stock_code,in_date,out_date,source_observed_at FROM trade_sw_member_history WHERE classification_version=%s AND {member_col}=%s AND in_date<=%s AND (out_date IS NULL OR out_date>%s) ORDER BY stock_code,in_date",('SW2021',code,target_date,start))
                    members=list(cursor.fetchall())
                    cursor.execute('SELECT trade_date,close_idx,coverage_status,source_observed_at FROM trade_sector_daily WHERE sector_code=%s AND sector_level=%s AND classification_version=%s AND data_source=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date',(code,level,'SW2021',industry_source,start,target_date))
                    industry=list(cursor.fetchall())
                    stock_codes=sorted({m['stock_code'] for m in members if m['stock_code'].endswith(('.SH','.SZ','.BJ'))})
                    prices=[]
                    for offset in range(0,len(stock_codes),300):
                        subset=stock_codes[offset:offset+300]
                        marks=','.join(['%s']*len(subset))
                        cursor.execute(f'SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount,rebuild_source,rebuild_validation_status,adjustment_asof FROM trade_stock_daily_qfq WHERE stock_code IN ({marks}) AND trade_date BETWEEN %s AND %s ORDER BY stock_code,trade_date',(*subset,start,target_date))
                        prices.extend(cursor.fetchall())
                    cursor.execute("SELECT stock_code,evidence_status FROM trade_security_daily_suspension WHERE trade_date=%s AND evidence_status IN ('confirmed','conflict')",(target_date,))
                    suspensions={r['stock_code']:r['evidence_status'] for r in cursor.fetchall()}
                    result['sectors'][name]={'industry_code':code,'members':members,'industry':industry,'prices':prices,'suspensions':suspensions}
                return result
        finally:
            connection.close()


stock_trend_factory = StockTrendRepository
