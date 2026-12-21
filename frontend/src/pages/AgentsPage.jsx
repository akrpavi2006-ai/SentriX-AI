import React, { useCallback, useEffect, useState } from 'react';
import { Bot, CheckCircle2, Clock, RefreshCw } from 'lucide-react';
import { extractErrorMessage, sentrixApi } from '../api/client';
import { EmptyState, ErrorBanner, LoadingState, SectionCard } from '../components/ui';
import { formatDateTime } from '../utils/format';

const AGENT_ROLES = {
  'Detection Agent': 'Observes metrics using rules, rolling z-score baselines, and Isolation Forest.',
  'Investigation Agent': 'Collects read-only contextual metrics, structured logs, and contradicting signals.',
  'Correlation Agent': 'Maps cross-service dependencies and temporal ordering without assuming causation.',
  'Diagnosis Agent': 'Validates evidence, calls Gemini (or honest fallback), and runs independent confidence scoring.',
};

export default function AgentsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const res = await sentrixApi.getAgentsStatus();
      setData(res);
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load]);

  if (loading) return <LoadingState message="Checking LangGraph agent status…" />;

  const agents = data?.agents || [];
  const history = data?.execution_history || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">AI Agents</h1>
          <p className="text-xs text-slate-400 mt-1">
            Coordinated LangGraph StateGraph workflow. Agents report idle unless a real execution is running.
          </p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 border border-navy-600 text-xs"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {agents.map((ag) => {
          const isIdle = ag.status === 'idle';
          const isRunning = ag.status === 'running';
          return (
            <SectionCard
              key={ag.agent_name}
              title={ag.agent_name}
              subtitle={AGENT_ROLES[ag.agent_name]}
              action={
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                    isRunning
                      ? 'bg-cyan-500/20 text-cyan-200 border-cyan-500/40'
                      : isIdle
                        ? 'bg-slate-500/15 text-slate-300 border-slate-500/35'
                        : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                  }`}
                >
                  {isIdle ? <Clock className="w-3 h-3" /> : <CheckCircle2 className="w-3 h-3" />}
                  {ag.status.toUpperCase()}
                </span>
              }
            >
              <div className="space-y-3 text-xs">
                <div className="p-3 rounded-lg bg-navy-900 border border-navy-700/60">
                  <div className="text-[10px] uppercase tracking-wider text-slate-500 mb-1">Latest Output Summary</div>
                  <div className="text-slate-200">{ag.output_summary || 'Waiting for trigger.'}</div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 text-slate-400">
                  <span>Last Run: <span className="font-mono text-slate-300">{formatDateTime(ag.completed_at)}</span></span>
                  <span>Duration: <span className="font-mono text-cyan-300">{ag.duration_ms != null ? `${ag.duration_ms.toFixed(1)} ms` : '—'}</span></span>
                </div>
                {ag.tools_used?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {ag.tools_used.map((t) => (
                      <span key={t} className="px-2 py-0.5 rounded bg-navy-800 border border-navy-600 font-mono text-[10px] text-cyan-200">
                        {t}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </SectionCard>
          );
        })}
      </div>

      <SectionCard title={`Execution History (${history.length})`} subtitle="Verified agent node invocations">
        {history.length === 0 ? (
          <EmptyState
            icon={Bot}
            title="No agent executions recorded yet"
            description="Agents remain idle until an anomaly scan or investigation is triggered."
          />
        ) : (
          <div tabIndex={0} role="region" aria-label="Agent execution history" className="table-wrapper">
            <table className="sentrix-table">
              <thead>
                <tr>
                  <th>Completed</th>
                  <th>Agent</th>
                  <th>Status</th>
                  <th>Duration</th>
                  <th>Output Summary</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h, idx) => (
                  <tr key={`${h.agent_name}-${h.completed_at}-${idx}`}>
                    <td className="font-mono text-[11px] text-slate-400 whitespace-nowrap">{formatDateTime(h.completed_at)}</td>
                    <td className="text-xs font-medium text-white">{h.agent_name}</td>
                    <td className="text-xs uppercase text-emerald-300">{h.status}</td>
                    <td className="font-mono text-xs text-cyan-300">{h.duration_ms != null ? `${h.duration_ms.toFixed(1)} ms` : '—'}</td>
                    <td className="text-xs text-slate-300 min-w-[240px]">{h.output_summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </div>
  );
}
