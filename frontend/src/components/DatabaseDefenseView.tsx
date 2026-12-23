import React, { useEffect, useState } from 'react';
import {
  Database,
  Play,
  Eye,
  Zap,
  Table2,
  ShieldCheck,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  Clock,
  GitBranch,
  Terminal,
  Copy,
  Check,
  Cpu,
  Lock,
} from 'lucide-react';
import type { SqlQueryMeta, TraceStep, User } from '../types';
import { apiFetch } from '../api';
import { useI18n } from '../i18n';

interface DatabaseDefenseViewProps {
  user: User | null;
  onRequireAuth: () => void;
  onDatabaseReset: () => Promise<void>;
}

type SubTab = 'queries' | 'console' | 'views' | 'triggers' | 'acid' | 'schema';

export const DatabaseDefenseView: React.FC<DatabaseDefenseViewProps> = ({ user, onRequireAuth, onDatabaseReset }) => {
  const { t } = useI18n();
  const [tab, setTab] = useState<SubTab>('queries');

  const [queries, setQueries] = useState<SqlQueryMeta[]>([]);
  const [queryCatFilter, setQueryCatFilter] = useState<string>('ALL');
  const [selectedQueryId, setSelectedQueryId] = useState<string>('Q01');
  const [dialect, setDialect] = useState<'sqlite' | 'oracle'>('sqlite');
  const [queryResult, setQueryResult] = useState<any>(null);
  const [runningQuery, setRunningQuery] = useState(false);
  const [copiedSql, setCopiedSql] = useState(false);
  const [explainData, setExplainData] = useState<any>(null);
  const [explaining, setExplaining] = useState(false);
  const [customExplain, setCustomExplain] = useState<any>(null);

  const [customSql, setCustomSql] = useState<string>(
    "SELECT e.event_code, e.title, v.name AS venue, e.base_price, vc.seats_left\nFROM events e\nJOIN venues v ON v.venue_id = e.venue_id\nJOIN vw_event_catalog vc ON vc.event_id = e.event_id\nORDER BY vc.seats_left ASC;"
  );
  const [customRes, setCustomRes] = useState<any>(null);
  const [customErr, setCustomErr] = useState<string | null>(null);
  const [runningCustom, setRunningCustom] = useState(false);

  const [views, setViews] = useState<any[]>([]);
  const [selectedView, setSelectedView] = useState<string>('vw_event_catalog');
  const [viewData, setViewData] = useState<any>(null);

  const [triggers, setTriggers] = useState<any[]>([]);
  const [triggerTestResult, setTriggerTestResult] = useState<any>(null);
  const [testingTrigger, setTestingTrigger] = useState<string | null>(null);

  const [acidResult, setAcidResult] = useState<{ scenario: string; rolled_back: boolean; trace: TraceStep[] } | null>(null);
  const [runningAcid, setRunningAcid] = useState<string | null>(null);

  const [schemaTables, setSchemaTables] = useState<any[]>([]);
  const [tablePreview, setTablePreview] = useState<{
    table: string;
    total_rows: number;
    columns: string[];
    rows: any[];
  } | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const loadTablePreview = async (tableName: string) => {
    setLoadingPreview(true);
    try {
      const res = await apiFetch<{ table: string; total_rows: number; columns: string[]; rows: any[] }>(
        `/api/db/tables/${encodeURIComponent(tableName)}/preview?limit=12`
      );
      setTablePreview(res);
    } finally {
      setLoadingPreview(false);
    }
  };

  const isAdmin = user?.role === 'ADMIN';

  useEffect(() => {
    if (!isAdmin) return;
    Promise.all([
      apiFetch<{ queries: SqlQueryMeta[] }>('/api/db/queries'),
      apiFetch<{ views: any[] }>('/api/db/views'),
      apiFetch<{ triggers: any[] }>('/api/db/triggers'),
      apiFetch<{ tables: any[] }>('/api/db/schema'),
      apiFetch<{ logs: any[] }>('/api/db/audit-logs?limit=25'),
    ])
      .then(([qRes, vRes, tRes, sRes, lRes]) => {
        setQueries(qRes.queries);
        setViews(vRes.views);
        setTriggers(tRes.triggers);
        setSchemaTables(sRes.tables);
        setAuditLogs(lRes.logs);
      })
      .catch(() => {});
  }, [isAdmin, user?.user_id]);

  const runQuery = async (qid: string) => {
    setSelectedQueryId(qid);
    setRunningQuery(true);
    setExplainData(null);
    try {
      const res = await apiFetch(`/api/db/queries/${qid}/run`, { method: 'POST' });
      setQueryResult(res);
    } finally {
      setRunningQuery(false);
    }
  };

  const runExplainQuery = async (qid: string) => {
    setExplaining(true);
    try {
      const res = await apiFetch(`/api/db/queries/${qid}/explain`, { method: 'POST' });
      setExplainData(res);
    } finally {
      setExplaining(false);
    }
  };

  const runExplainCustom = async () => {
    setExplaining(true);
    setCustomErr(null);
    try {
      const res = await apiFetch('/api/db/custom-sql/explain', {
        method: 'POST',
        body: JSON.stringify({ sql: customSql }),
      });
      setCustomExplain(res);
    } catch (err: any) {
      setCustomErr(err.message);
    } finally {
      setExplaining(false);
    }
  };

  useEffect(() => {
    if (!isAdmin) return;
    if (queries.length > 0 && !queryResult) {
      runQuery('Q01');
    }
  }, [isAdmin, queries]);

  const loadViewRows = async (vname: string) => {
    setSelectedView(vname);
    const res = await apiFetch(`/api/db/views/${vname}?limit=20`);
    setViewData(res);
  };

  useEffect(() => {
    if (!isAdmin) return;
    if (tab === 'views') loadViewRows(selectedView);
    if (tab === 'console' && !customRes && !runningCustom) runCustomSql();
    if (tab === 'schema') {
      apiFetch<{ logs: any[] }>('/api/db/audit-logs?limit=25').then((r) => setAuditLogs(r.logs));
    }
  }, [isAdmin, tab]);

  if (!isAdmin) {
    return (
      <main className="max-w-xl mx-auto px-4 py-20">
        <div className="bg-[#121216] rounded-lg border border-zinc-800 p-8 text-center">
          <div className="w-11 h-11 rounded-md bg-zinc-900 border border-zinc-800 text-[#FF2E54] flex items-center justify-center mx-auto mb-4">
            <Lock className="w-5 h-5" />
          </div>
          <h1 className="font-display font-bold text-2xl text-white">Administrator Access Required</h1>
          <p className="text-sm text-zinc-400 mt-2 leading-relaxed">
            The Relational Database Inspector, SQL Console, and ACID Sandbox are restricted to verified{' '}
            <code className="font-mono text-xs text-zinc-200">ADMIN</code> accounts.
          </p>
          {!user && (
            <button
              onClick={onRequireAuth}
              className="mt-6 px-5 py-2.5 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-sm font-semibold"
            >
              Sign In as Administrator
            </button>
          )}
        </div>
      </main>
    );
  }

  const runTriggerTest = async (scenario: string) => {
    setTestingTrigger(scenario);
    setTriggerTestResult(null);
    try {
      const res = await apiFetch('/api/db/triggers/test', {
        method: 'POST',
        body: JSON.stringify({ scenario }),
      });
      setTriggerTestResult(res);
    } finally {
      setTestingTrigger(null);
    }
  };

  const runAcidSim = async (scenario: string) => {
    setRunningAcid(scenario);
    setAcidResult(null);
    try {
      const res = await apiFetch<any>('/api/db/transactions/simulate', {
        method: 'POST',
        body: JSON.stringify({ scenario }),
      });
      setAcidResult(res);
    } finally {
      setRunningAcid(null);
    }
  };

  const runCustomSql = async (sqlOverride?: string) => {
    const sqlText = sqlOverride ?? customSql;
    if (sqlOverride) setCustomSql(sqlOverride);
    setRunningCustom(true);
    setCustomErr(null);
    try {
      const res = await apiFetch('/api/db/custom-sql', {
        method: 'POST',
        body: JSON.stringify({ sql: sqlText }),
      });
      setCustomRes(res);
    } catch (err: any) {
      setCustomRes(null);
      setCustomErr(err.message);
    } finally {
      setRunningCustom(false);
    }
  };

  const handleCopySql = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedSql(true);
      setTimeout(() => setCopiedSql(false), 1200);
    } catch {
      // ignore
    }
  };

  const handleResetDb = async () => {
    setResetMsg(null);
    try {
      const res = await apiFetch<{ message: string }>('/api/db/reset', { method: 'POST' });
      setResetMsg(res.message);
      await onDatabaseReset();
      const [sRes, lRes] = await Promise.all([
        apiFetch<{ tables: any[] }>('/api/db/schema'),
        apiFetch<{ logs: any[] }>('/api/db/audit-logs?limit=25'),
      ]);
      setSchemaTables(sRes.tables);
      setAuditLogs(lRes.logs);
    } catch (err: any) {
      setResetMsg(`Error: ${err.message}`);
    }
  };

  const activeQuery = queries.find((q) => q.id === selectedQueryId);
  const activeViewMeta = views.find((v) => v.name === selectedView);

  return (
    <main className="max-w-[1360px] mx-auto px-4 sm:px-6 py-8 pb-20">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="font-display font-extrabold text-3xl tracking-tight text-white">
            Database Inspector
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            22 tables (3NF), 22 SQL queries (SQLite &amp; Oracle APEX), 4 views, 8 triggers, 3 ACID savepoint flows
          </p>
        </div>

        {user?.role === 'ADMIN' && (
          <button
            onClick={handleResetDb}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md border border-zinc-700 bg-zinc-900 hover:bg-zinc-800 text-xs font-semibold text-zinc-200 self-start sm:self-auto"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset Seed DB</span>
          </button>
        )}
      </div>

      {resetMsg && (
        <div className="mb-5 p-3.5 rounded-md bg-emerald-950/50 border border-emerald-800 text-emerald-200 text-xs font-semibold">
          {resetMsg}
        </div>
      )}

      {/* Underline Sub-navigation Tabs */}
      <div className="flex flex-wrap gap-6 border-b border-zinc-800 mb-6">
        {[
          { id: 'queries' as const, label: '22 SQL Queries', icon: Play },
          { id: 'console' as const, label: 'Custom SQL Console', icon: Terminal },
          { id: 'views' as const, label: '4 Views', icon: Eye },
          { id: 'triggers' as const, label: '8 Triggers', icon: Zap },
          { id: 'acid' as const, label: '3 ACID Labs', icon: GitBranch },
          { id: 'schema' as const, label: '22-Table Schema & Audit', icon: Table2 },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`pb-3 -mb-px inline-flex items-center gap-2 text-sm font-semibold border-b-2 transition-colors ${
              tab === t.id
                ? 'border-white text-white'
                : 'border-transparent text-zinc-500 hover:text-zinc-200'
            }`}
          >
            <t.icon className="w-4 h-4" />
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      {/* TAB 1: 22 SQL QUERIES */}
      {tab === 'queries' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-1.5">
            {['ALL', 'Filtering', 'Aggregates', 'HAVING', 'Multi-Table', 'Subqueries', 'Set Operations', 'Window', 'DML'].map((cat) => (
              <button
                key={cat}
                onClick={() => setQueryCatFilter(cat)}
                className={`px-3 py-1 rounded text-xs font-medium border transition-colors ${
                  queryCatFilter === cat
                    ? 'bg-white text-zinc-950 border-white font-semibold'
                    : 'bg-zinc-900 text-zinc-400 border-zinc-800 hover:border-zinc-600'
                }`}
              >
                {cat === 'ALL' ? `All (${queries.length})` : cat}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-[340px_1fr] gap-5 items-start">
            <div className="bg-[#121216] rounded-lg border border-zinc-800 p-2 max-h-[680px] overflow-y-auto space-y-1">
              {queries
                .filter((q) => queryCatFilter === 'ALL' || q.category.toLowerCase().includes(queryCatFilter.toLowerCase()))
                .map((q) => {
                  const active = q.id === selectedQueryId;
                  return (
                    <button
                      key={q.id}
                      onClick={() => runQuery(q.id)}
                      className={`w-full text-left px-3 py-2.5 rounded transition-colors border ${
                        active
                          ? 'bg-zinc-100 text-zinc-950 border-white'
                          : 'bg-transparent border-transparent hover:bg-zinc-900 text-zinc-200'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`font-mono text-xs font-bold ${active ? 'text-[#FF2E54]' : 'text-[#FF2E54]'}`}>
                          {q.id}
                        </span>
                        <span
                          className={`text-[10px] font-medium px-2 py-0.5 rounded truncate max-w-[180px] ${
                            active ? 'bg-zinc-200 text-zinc-700' : 'bg-zinc-900 text-zinc-500'
                          }`}
                        >
                          {q.category}
                        </span>
                      </div>
                      <div className="text-xs font-semibold mt-1 leading-snug">{q.title}</div>
                    </button>
                  );
                })}
            </div>

            <div className="space-y-4 min-w-0">
              {activeQuery && (
                <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
                    <div>
                      <div className="flex items-center gap-2 mb-1">
                        <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-[#FF2E54]/15 text-[#FF2E54]">
                          {activeQuery.id}
                        </span>
                        <span className="text-xs text-zinc-500">{activeQuery.category}</span>
                      </div>
                      <h2 className="font-display font-bold text-lg text-white">{activeQuery.title}</h2>
                      <p className="text-xs text-zinc-400 mt-1">{activeQuery.purpose}</p>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <div className="inline-flex rounded border border-zinc-800 bg-zinc-900 p-0.5 text-xs font-semibold">
                        <button
                          onClick={() => setDialect('sqlite')}
                          className={`px-3 py-1 rounded ${
                            dialect === 'sqlite' ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-400 hover:text-white'
                          }`}
                        >
                          SQLite 3
                        </button>
                        <button
                          onClick={() => setDialect('oracle')}
                          className={`px-3 py-1 rounded ${
                            dialect === 'oracle' ? 'bg-zinc-100 text-zinc-950' : 'text-zinc-400 hover:text-white'
                          }`}
                        >
                          Oracle APEX
                        </button>
                      </div>
                      <button
                        onClick={() => handleCopySql(dialect === 'sqlite' ? activeQuery.sqlite_sql : activeQuery.oracle_sql)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded border border-zinc-800 bg-zinc-900 hover:bg-zinc-800 text-xs font-medium text-zinc-200"
                      >
                        {copiedSql ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                        <span>{copiedSql ? 'Copied' : 'Copy'}</span>
                      </button>
                      <button
                        onClick={() => runExplainQuery(activeQuery.id)}
                        disabled={explaining}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-cyan-500/40 bg-cyan-950/30 hover:bg-cyan-950/60 text-cyan-300 text-xs font-semibold"
                      >
                        <Cpu className="w-3.5 h-3.5" />
                        <span>{explaining ? 'Analyzing...' : t('explainPlan')}</span>
                      </button>
                      <button
                        onClick={() => runQuery(activeQuery.id)}
                        disabled={runningQuery}
                        className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold"
                      >
                        <Play className="w-3.5 h-3.5" />
                        {runningQuery ? 'Running...' : t('runQuery')}
                      </button>
                    </div>
                  </div>

                  <pre className="rounded bg-[#09090B] border border-zinc-800 text-zinc-200 p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                    {dialect === 'sqlite' ? activeQuery.sqlite_sql : activeQuery.oracle_sql}
                  </pre>

                  {queryResult?.sandboxed_dml && (
                    <div className="mt-3 p-3 rounded bg-amber-950/40 border border-amber-800/70 text-amber-200 text-xs flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 text-amber-400 shrink-0" />
                      <span>
                        <strong>DML Executed ({queryResult.affected_rows} row(s) affected):</strong> {queryResult.note}
                      </span>
                    </div>
                  )}

                  {explainData && (
                    <div className="mt-4 rounded-lg bg-[#09090B] border border-cyan-500/30 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-xs font-bold text-cyan-300">
                          <Cpu className="w-4 h-4" />
                          <span>SQLite EXPLAIN QUERY PLAN — {explainData.query_id}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                          <span className="px-2 py-0.5 rounded bg-emerald-950/70 border border-emerald-800/70 text-emerald-300">
                            Index Hits: {explainData.index_hits}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-amber-950/60 border border-amber-800/70 text-amber-300">
                            Table Scans: {explainData.table_scans}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-zinc-900 border border-zinc-700 text-zinc-200">
                            5-run avg: {explainData.avg_ms} ms
                          </span>
                        </div>
                      </div>
                      <div className="space-y-1.5 font-mono text-xs">
                        {explainData.steps.map((st: any, idx: number) => (
                          <div
                            key={idx}
                            className="flex flex-wrap items-center gap-2 px-3 py-2 rounded bg-[#121216] border border-zinc-800/90"
                          >
                            <span
                              className={`text-[10px] font-bold px-2 py-0.5 rounded shrink-0 ${
                                st.kind === 'COVERING INDEX'
                                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                                  : st.kind === 'INDEX SEARCH'
                                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                                  : st.kind === 'TABLE SCAN'
                                  ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                                  : 'bg-zinc-800 text-zinc-400'
                              }`}
                            >
                              {st.kind}
                            </span>
                            <span className="text-zinc-200 break-all">{st.detail}</span>
                          </div>
                        ))}
                      </div>
                      <div className="text-[11px] text-zinc-500">
                        Active schema indexes ({explainData.total_custom_indexes}):{' '}
                        {explainData.indexes.map((ix: any) => ix.name).join(', ')}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {queryResult && (
                <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
                  <div className="px-4 py-3 border-b border-zinc-800 flex items-center justify-between text-xs">
                    <span className="font-semibold text-white">Result Set ({queryResult.row_count} rows)</span>
                    <span className="inline-flex items-center gap-1 text-emerald-400 font-mono">
                      <Clock className="w-3.5 h-3.5" />
                      {queryResult.elapsed_ms} ms
                    </span>
                  </div>
                  <div className="overflow-x-auto max-h-[360px]">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-zinc-900 text-zinc-400 font-mono text-[11px] sticky top-0 border-b border-zinc-800">
                        <tr>
                          {queryResult.columns.map((col: string) => (
                            <th key={col} className="px-3.5 py-2.5 whitespace-nowrap">
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-zinc-800/80 tabular-nums">
                        {queryResult.rows.map((row: any, rIdx: number) => (
                          <tr key={rIdx} className="hover:bg-zinc-900/50">
                            {queryResult.columns.map((col: string) => (
                              <td key={col} className="px-3.5 py-2 text-zinc-200 whitespace-nowrap max-w-[260px] truncate">
                                {row[col] === null ? <span className="text-zinc-600">NULL</span> : String(row[col])}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: READ-ONLY CUSTOM SQL CONSOLE */}
      {tab === 'console' && (
        <div className="space-y-4">
          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
              <div>
                <h2 className="font-display font-bold text-lg text-white flex items-center gap-2">
                  <Terminal className="w-5 h-5 text-[#FF2E54]" />
                  Read-Only SQL Console
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Run any <code className="font-mono text-zinc-200">SELECT</code>, <code className="font-mono text-zinc-200">WITH</code>, or{' '}
                  <code className="font-mono text-zinc-200">EXPLAIN</code> query against all 22 tables (OS read-only mode).
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={runExplainCustom}
                  disabled={explaining}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md border border-cyan-500/40 bg-cyan-950/30 hover:bg-cyan-950/60 text-cyan-300 text-xs font-semibold"
                >
                  <Cpu className="w-3.5 h-3.5" />
                  <span>{t('explainPlan')}</span>
                </button>
                <button
                  onClick={() => runCustomSql()}
                  disabled={runningCustom}
                  className="inline-flex items-center gap-1.5 px-5 py-2 rounded-md bg-[#FF2E54] hover:bg-[#E11D48] text-white text-xs font-semibold"
                >
                  <Play className="w-3.5 h-3.5" />
                  <span>{runningCustom ? 'Executing...' : 'Run Query (Ctrl+Enter)'}</span>
                </button>
              </div>
            </div>

              <div className="flex flex-wrap gap-1.5 mb-3">
              {[
                {
                  label: 'Verified Resale Margin',
                  sql: "SELECT e.title, rl.original_price, rl.asking_price, ROUND(100.0 * rl.asking_price / rl.original_price, 1) AS pct_of_face, u.full_name AS seller\nFROM resale_listings rl JOIN events e ON e.event_id = rl.event_id JOIN users u ON u.user_id = rl.seller_id\nWHERE rl.status = 'ACTIVE' ORDER BY pct_of_face DESC;",
                },
                {
                  label: 'Loyalty Leaderboard',
                  sql: "SELECT u.full_name, u.username, SUM(l.points_delta) AS total_points, COUNT(*) AS entries\nFROM loyalty_ledger l JOIN users u ON u.user_id = l.user_id\nGROUP BY u.user_id ORDER BY total_points DESC;",
                },
                {
                  label: 'Venues GPS & Occupancy',
                  sql: "SELECT v.name, v.latitude, v.longitude, COUNT(DISTINCT e.event_id) AS events, ROUND(AVG(r.occupancy_pct),1) AS avg_occ\nFROM venues v JOIN events e ON e.venue_id = v.venue_id\nJOIN vw_organizer_revenue r ON r.event_id = e.event_id\nGROUP BY v.venue_id ORDER BY avg_occ DESC;",
                },
              ].map((ex) => (
                <button
                  key={ex.label}
                  onClick={() => runCustomSql(ex.sql)}
                  className="text-[11px] font-medium px-2.5 py-1 rounded bg-zinc-900 border border-zinc-800 hover:border-zinc-500 text-zinc-300 transition-colors"
                >
                  {ex.label}
                </button>
              ))}
            </div>

            <textarea
              rows={6}
              value={customSql}
              onChange={(e) => setCustomSql(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                  e.preventDefault();
                  runCustomSql();
                }
              }}
              className="w-full rounded bg-[#09090B] border border-zinc-800 text-zinc-100 p-4 text-xs font-mono leading-relaxed focus:outline-none focus:border-zinc-500"
              spellCheck={false}
            />

            {customErr && (
              <div className="mt-3 p-3 rounded bg-rose-950/60 border border-rose-800 text-xs text-rose-200 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-[#FF2E54]" />
                <span className="font-mono">{customErr}</span>
              </div>
            )}

            {customExplain && (
              <div className="mt-4 rounded-lg bg-[#09090B] border border-cyan-500/30 p-4 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-bold text-cyan-300 flex items-center gap-1.5">
                    <Cpu className="w-4 h-4" />
                    EXPLAIN QUERY PLAN (Custom SQL)
                  </span>
                  <div className="flex items-center gap-2 font-mono text-[11px]">
                    <span className="px-2 py-0.5 rounded bg-emerald-950/70 border border-emerald-800/70 text-emerald-300">
                      Index Hits: {customExplain.index_hits}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-amber-950/60 border border-amber-800/70 text-amber-300">
                      Table Scans: {customExplain.table_scans}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-zinc-900 border border-zinc-700 text-zinc-200">
                      5-run avg: {customExplain.avg_ms} ms
                    </span>
                  </div>
                </div>
                <div className="space-y-1.5 font-mono text-xs">
                  {customExplain.steps.map((st: any, idx: number) => (
                    <div key={idx} className="flex flex-wrap items-center gap-2 px-3 py-1.5 rounded bg-[#121216] border border-zinc-800">
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                          st.kind === 'COVERING INDEX'
                            ? 'bg-cyan-500/20 text-cyan-300'
                            : st.kind === 'INDEX SEARCH'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : st.kind === 'TABLE SCAN'
                            ? 'bg-amber-500/15 text-amber-300'
                            : 'bg-zinc-800 text-zinc-400'
                        }`}
                      >
                        {st.kind}
                      </span>
                      <span className="text-zinc-200">{st.detail}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {customRes && (
            <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
              <div className="px-4 py-3 border-b border-zinc-800 flex items-center justify-between text-xs">
                <span className="font-semibold text-white">
                  Returned {customRes.row_count} row(s){customRes.truncated ? ' (capped at 100)' : ''}
                </span>
                <span className="inline-flex items-center gap-1 text-emerald-400 font-mono">
                  <Clock className="w-3.5 h-3.5" />
                  {customRes.elapsed_ms} ms
                </span>
              </div>
              <div className="overflow-x-auto max-h-[380px]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-900 text-zinc-400 font-mono text-[11px] sticky top-0 border-b border-zinc-800">
                    <tr>
                      {customRes.columns.map((col: string) => (
                        <th key={col} className="px-3.5 py-2.5 whitespace-nowrap">
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/80 tabular-nums">
                    {customRes.rows.map((row: any, rIdx: number) => (
                      <tr key={rIdx} className="hover:bg-zinc-900/50">
                        {customRes.columns.map((col: string) => (
                          <td key={col} className="px-3.5 py-2 text-zinc-200 whitespace-nowrap max-w-[280px] truncate">
                            {row[col] === null ? <span className="text-zinc-600">NULL</span> : String(row[col])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: 4 VIEWS */}
      {tab === 'views' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {views.map((v) => {
              const active = v.name === selectedView;
              return (
                <button
                  key={v.name}
                  onClick={() => loadViewRows(v.name)}
                  className={`text-left p-4 rounded-lg border transition-colors ${
                    active
                      ? 'bg-zinc-100 text-zinc-950 border-white'
                      : 'bg-[#121216] text-white border-zinc-800 hover:border-zinc-600'
                  }`}
                >
                  <div className="font-mono text-xs font-bold flex items-center justify-between gap-2">
                    <span className="truncate">{v.name}</span>
                    <span className={`px-2 py-0.5 rounded text-[10px] shrink-0 ${active ? 'bg-zinc-200 text-zinc-800' : 'bg-zinc-900 text-zinc-400'}`}>
                      {v.row_count} rows
                    </span>
                  </div>
                  <p className={`text-xs mt-1.5 leading-snug ${active ? 'text-zinc-700' : 'text-zinc-400'}`}>
                    {v.purpose}
                  </p>
                </button>
              );
            })}
          </div>

          {activeViewMeta && (
            <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
              <div className="text-xs font-mono text-zinc-400 mb-2">{activeViewMeta.name}</div>
              <pre className="rounded bg-[#09090B] border border-zinc-800 text-zinc-200 p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                {activeViewMeta.sql}
              </pre>
            </div>
          )}

          {viewData && (
            <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
              <div className="px-4 py-3 border-b border-zinc-800 text-xs font-mono text-zinc-300">
                SELECT * FROM {viewData.view_name} LIMIT 20
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-900 text-zinc-400 font-mono text-[11px] border-b border-zinc-800">
                    <tr>
                      {viewData.columns.map((c: string) => (
                        <th key={c} className="px-3 py-2 whitespace-nowrap">{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/80 tabular-nums">
                    {viewData.rows.map((r: any, idx: number) => (
                      <tr key={idx} className="hover:bg-zinc-900/50">
                        {viewData.columns.map((c: string) => (
                          <td key={c} className="px-3 py-2 whitespace-nowrap max-w-[220px] truncate text-zinc-200">
                            {r[c] === null ? 'NULL' : String(r[c])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: 6 TRIGGERS */}
      {tab === 'triggers' && (
        <div className="space-y-5">
          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <h2 className="font-display font-bold text-base text-white mb-1">
              Live Trigger Sandbox Proofs
            </h2>
            <p className="text-xs text-zinc-400 mb-4">
              Fires each SQLite trigger inside a rolled-back transaction and returns the exact engine output.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              {[
                { id: 'double_booking', title: 'Double-Booking Block', sub: 'trg_prevent_double_seat_booking' },
                { id: 'promo_overuse', title: 'Exhausted Promo VIP50', sub: 'trg_prevent_promo_overuse' },
                { id: 'cancelled_event', title: 'Cancelled Event Block', sub: 'trg_prevent_cancelled_event_order' },
                { id: 'resale_anti_scalper', title: 'Anti-Scalper 120% Cap', sub: 'trg_resale_anti_scalper' },
                { id: 'refund_sync', title: 'Refund & Waitlist Sync', sub: 'trg_ticket_refund_audit' },
              ].map((btn) => (
                <button
                  key={btn.id}
                  onClick={() => runTriggerTest(btn.id)}
                  disabled={testingTrigger !== null}
                  className="text-left p-3.5 rounded-md border border-zinc-800 bg-zinc-900 hover:bg-zinc-800 hover:border-zinc-600 transition-colors"
                >
                  <div className="text-xs font-semibold text-white flex items-center gap-1.5">
                    <Zap className="w-3.5 h-3.5 text-[#FF2E54]" />
                    <span>{testingTrigger === btn.id ? 'Executing...' : btn.title}</span>
                  </div>
                  <div className="font-mono text-[10.5px] text-zinc-500 mt-1 truncate">{btn.sub}</div>
                </button>
              ))}
            </div>

            {triggerTestResult && (
              <div className="mt-4 p-4 rounded-md bg-emerald-950/40 border border-emerald-800/80 text-xs text-emerald-200">
                <div className="font-bold flex items-center gap-2 mb-1 text-white">
                  {triggerTestResult.outcome === 'BLOCKED' ? (
                    <AlertTriangle className="w-4 h-4 text-[#FF2E54]" />
                  ) : (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  )}
                  <span>
                    {triggerTestResult.trigger_name} — {triggerTestResult.outcome}
                  </span>
                </div>
                <p className="text-zinc-300 mb-2">{triggerTestResult.detail}</p>
                {triggerTestResult.db_error && (
                  <pre className="p-2.5 rounded bg-[#09090B] border border-zinc-800 text-rose-300 font-mono text-[11px] whitespace-pre-wrap break-words">
                    sqlite3.IntegrityError: {triggerTestResult.db_error}
                  </pre>
                )}
                {triggerTestResult.audit_preview && (
                  <pre className="p-2.5 rounded bg-[#09090B] border border-zinc-800 text-emerald-300 font-mono text-[11px] overflow-x-auto">
                    {JSON.stringify(triggerTestResult.audit_preview, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {triggers.map((tr) => (
              <div key={tr.name} className="bg-[#121216] rounded-lg border border-zinc-800 p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="font-mono text-xs font-bold text-white">{tr.name}</span>
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-zinc-900 border border-zinc-800 text-zinc-400">
                    ON {tr.table_name}
                  </span>
                </div>
                <pre className="rounded bg-[#09090B] border border-zinc-800 text-zinc-300 p-3 text-[11px] font-mono whitespace-pre-wrap break-words leading-relaxed">
                  {tr.sql}
                </pre>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 5: 3 ACID SAVEPOINT LABS */}
      {tab === 'acid' && (
        <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
          <h2 className="font-display font-bold text-base text-white mb-1">
            ACID Transactions &amp; SAVEPOINT Rollback Simulator
          </h2>
          <p className="text-xs text-zinc-400 mb-4">
            Executes real multi-statement transactions with a simulated mid-flight failure to verify{' '}
            <code className="font-mono text-zinc-200">BEGIN IMMEDIATE → SAVEPOINT → ROLLBACK TO → ROLLBACK</code>.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              {
                id: 'tx1_checkout_rollback',
                badge: 'TX-1',
                title: 'Multi-Seat Checkout Rollback',
                sp: 'sp_seats_locked',
                desc: 'Locks seat & order, creates savepoint, simulates payment timeout and rolls back leaving 0 orphan tickets.',
              },
              {
                id: 'tx2_refund_rollback',
                badge: 'TX-2',
                title: 'Partial Ticket Refund Rollback',
                sp: 'sp_before_refund',
                desc: 'Marks ticket REFUNDED + credits wallet, simulates bank reversal failure and rolls back keeping ticket VALID.',
              },
              {
                id: 'tx3_cancel_rollback',
                badge: 'TX-3',
                title: 'Bulk Event Cancel Rollback',
                sp: 'sp_event_cancel',
                desc: 'Cancels event & queues bulk refunds across buyers, simulates outage and rolls back with 0 partial refunds.',
              },
            ].map((sc) => (
              <div key={sc.id} className="rounded-lg border border-zinc-800 bg-zinc-900/70 p-4 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-[#FF2E54] text-white">{sc.badge}</span>
                    <span className="font-mono text-[10.5px] text-zinc-400">{sc.sp}</span>
                  </div>
                  <h3 className="font-display font-bold text-sm text-white">{sc.title}</h3>
                  <p className="text-xs text-zinc-400 mt-1.5 leading-relaxed">{sc.desc}</p>
                </div>
                <button
                  onClick={() => runAcidSim(sc.id)}
                  disabled={runningAcid !== null}
                  className="mt-4 w-full py-2 rounded-md bg-white hover:bg-zinc-200 text-zinc-950 text-xs font-semibold transition-colors"
                >
                  {runningAcid === sc.id ? 'Simulating...' : 'Run Rollback Proof'}
                </button>
              </div>
            ))}
          </div>

          {acidResult && (
            <div className="mt-5 p-4 rounded-lg bg-emerald-950/40 border border-emerald-800/80 text-xs">
              <div className="font-bold text-emerald-300 flex items-center gap-2 mb-2">
                <CheckCircle2 className="w-4 h-4" />
                <span>ACID Atomicity Verified — Zero Partial State Committed ({acidResult.scenario})</span>
              </div>
              <div className="font-mono text-[11px] bg-[#09090B] border border-zinc-800 text-zinc-200 rounded p-3.5 space-y-1.5">
                {acidResult.trace.map((st, idx) => (
                  <div key={idx}>
                    <span className="text-[#FF2E54] font-bold">{st.step}:</span>{' '}
                    <span>{st.detail}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 6: 22-TABLE SCHEMA, LIVE ROW PREVIEW, RBAC MATRIX & AUDIT LOG */}
      {tab === 'schema' && (
        <div className="space-y-6">
          {tablePreview && (
            <div className="bg-[#121216] rounded-lg border border-[#FF2E54]/40 overflow-hidden">
              <div className="px-4 py-3 bg-zinc-900 border-b border-zinc-800 flex items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <Table2 className="w-4 h-4 text-[#FF2E54]" />
                  <span className="font-mono font-bold text-white">{tablePreview.table}</span>
                  <span className="text-zinc-400">
                    (showing {tablePreview.rows.length} of {tablePreview.total_rows} live rows)
                  </span>
                </div>
                <button
                  onClick={() => setTablePreview(null)}
                  className="text-xs text-zinc-400 hover:text-white"
                >
                  Close Preview
                </button>
              </div>
              {tablePreview.rows.length === 0 ? (
                <div className="p-6 text-center text-xs text-zinc-500">
                  Table <code className="font-mono text-zinc-300">{tablePreview.table}</code> currently has 0 rows.
                </div>
              ) : (
                <div className="overflow-x-auto max-h-72">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-zinc-950 text-zinc-400 font-mono text-[11px] sticky top-0 border-b border-zinc-800">
                      <tr>
                        {tablePreview.columns.map((c) => (
                          <th key={c} className="px-3 py-2 whitespace-nowrap">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-zinc-800/80 tabular-nums">
                      {tablePreview.rows.map((r, idx) => (
                        <tr key={idx} className="hover:bg-zinc-900/50">
                          {tablePreview.columns.map((c) => (
                            <td key={c} className="px-3 py-1.5 text-zinc-200 whitespace-nowrap max-w-[220px] truncate">
                              {r[c] === null ? <span className="text-zinc-600">NULL</span> : String(r[c])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {schemaTables.map((tbl) => (
              <div
                key={tbl.table}
                className={`bg-[#121216] rounded-lg border overflow-hidden transition-colors ${
                  tablePreview?.table === tbl.table ? 'border-[#FF2E54]' : 'border-zinc-800'
                }`}
              >
                <div className="px-4 py-2.5 bg-zinc-900 border-b border-zinc-800 flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-white flex items-center gap-1.5 truncate">
                    <Database className="w-3.5 h-3.5 text-[#FF2E54] shrink-0" />
                    {tbl.table}
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-[11px] font-mono text-zinc-400 tabular-nums">{tbl.row_count} rows</span>
                    <button
                      type="button"
                      disabled={loadingPreview}
                      onClick={() => {
                        loadTablePreview(tbl.table);
                        window.scrollTo({ top: 140, behavior: 'smooth' });
                      }}
                      className="text-[10px] font-semibold px-2 py-0.5 rounded bg-zinc-800 hover:bg-[#FF2E54] text-zinc-200 hover:text-white transition-colors"
                    >
                      Rows
                    </button>
                  </div>
                </div>
                <div className="p-3 space-y-1 text-xs">
                  {tbl.columns.map((c: any) => {
                    const fk = tbl.foreign_keys.find((f: any) => f.column === c.name);
                    return (
                      <div key={c.name} className="flex items-center justify-between gap-2 py-0.5">
                        <div className="flex items-center gap-1.5 min-w-0">
                          {c.pk && (
                            <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-950/80 text-amber-300 border border-amber-800/70">
                              PK
                            </span>
                          )}
                          {fk && (
                            <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-sky-950/80 text-sky-300 border border-sky-800/70">
                              FK
                            </span>
                          )}
                          <span className="font-mono text-zinc-200 truncate">{c.name}</span>
                        </div>
                        <span className="text-[10.5px] font-mono text-zinc-500 shrink-0">
                          {fk ? `→ ${fk.ref_table}` : c.type}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>

          <div className="bg-[#121216] rounded-lg border border-zinc-800 p-5">
            <h2 className="font-display font-bold text-base text-white mb-3 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              Role-Based Access Control (RBAC) Matrix
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-400 border-b border-zinc-800">
                  <tr>
                    <th className="px-4 py-2.5 font-semibold">Capability</th>
                    <th className="px-4 py-2.5 font-semibold">CUSTOMER (customer)</th>
                    <th className="px-4 py-2.5 font-semibold">ORGANIZER (organizer)</th>
                    <th className="px-4 py-2.5 font-semibold">ADMIN (admin)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/80">
                  {[
                    ['Browse Events, Seat Maps & Book Tickets', 'Allowed', 'Allowed', 'Allowed'],
                    ['View Own QR Passes, Transfer & Self-Refund', 'Allowed', 'Allowed', 'Allowed'],
                    ['Organizer Studio Analytics (vw_organizer_revenue)', '403 Blocked', 'Allowed', 'Allowed'],
                    ['Publish / Edit Events, Gate Check-In, Bulk Cancel', '403 Blocked', 'Allowed', 'Allowed'],
                    ['Hard-Delete Events & Reset Seed DB', '403 Blocked', '403 Blocked', 'Allowed'],
                  ].map(([cap, c, o, a]) => (
                    <tr key={cap}>
                      <td className="px-4 py-2.5 font-medium text-zinc-200">{cap}</td>
                      {[c, o, a].map((val, idx) => (
                        <td key={idx} className="px-4 py-2.5">
                          <span
                            className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                              val === 'Allowed'
                                ? 'bg-emerald-950/70 text-emerald-400 border border-emerald-800/70'
                                : 'bg-rose-950/70 text-rose-400 border border-rose-800/70'
                            }`}
                          >
                            {val}
                          </span>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-[#121216] rounded-lg border border-zinc-800 overflow-hidden">
            <div className="px-5 py-3.5 border-b border-zinc-800">
              <h2 className="font-display font-bold text-base text-white">
                Trigger Audit Ledger (<code className="font-mono text-xs text-zinc-400">audit_logs</code>)
              </h2>
            </div>
            <div className="overflow-x-auto max-h-72">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-400 font-mono text-[11px] border-b border-zinc-800">
                  <tr>
                    <th className="px-4 py-2">ID</th>
                    <th className="px-4 py-2">Action</th>
                    <th className="px-4 py-2">Table</th>
                    <th className="px-4 py-2">Actor</th>
                    <th className="px-4 py-2">Summary</th>
                    <th className="px-4 py-2">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/80">
                  {auditLogs.map((l) => (
                    <tr key={l.log_id} className="hover:bg-zinc-900/50">
                      <td className="px-4 py-2 font-mono text-zinc-500">#{l.log_id}</td>
                      <td className="px-4 py-2 font-mono font-bold text-[#FF2E54]">{l.action_type}</td>
                      <td className="px-4 py-2 font-mono text-zinc-400">{l.table_name}</td>
                      <td className="px-4 py-2 text-zinc-300">{l.actor}</td>
                      <td className="px-4 py-2 text-zinc-200">{l.summary}</td>
                      <td className="px-4 py-2 font-mono text-zinc-500 whitespace-nowrap">{l.logged_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </main>
  );
};
