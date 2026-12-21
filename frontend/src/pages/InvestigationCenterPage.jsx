import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Clock, Loader2, Play, SearchCode, ShieldCheck } from 'lucide-react';
import { extractErrorMessage, sentrixApi } from '../api/client';
import {
  EmptyState,
  EngineBadge,
  ErrorBanner,
  LoadingState,
  SectionCard,
  SeverityBadge,
  SourceBadge,
} from '../components/ui';
import { formatDateTime } from '../utils/format';

export default function InvestigationCenterPage() {
  const [investigations, setInvestigations] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [selected, setSelected] = useState(null);
  const [starting, setStarting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const [invData, audData] = await Promise.all([
        sentrixApi.getInvestigations(),
        sentrixApi.getAuditLogs(25),
      ]);
      const list = invData.investigations || [];
      setInvestigations(list);
      setAuditLogs(audData.audit_logs || []);
      setSelected((prev) => prev ? list.find((i) => i.investigation_id === prev.investigation_id) || list[0] : list[0] || null);
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleStart = async () => {
    setStarting(true);
    setError('');
    try {
      const created = await sentrixApi.startInvestigation({
        trigger_reason: 'Operator launched multi-agent investigation from Investigation Center',
      });
      await load();
      setSelected(created);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setStarting(false);
    }
  };

  if (loading) return <LoadingState message="Loading investigations and audit trail…" />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Investigation Center</h1>
          <p className="text-xs text-slate-400 mt-1">
            Launch coordinated read-only LangGraph workflows across Detection, Investigation, Correlation, and Diagnosis agents.
          </p>
        </div>
        <button
          onClick={handleStart}
          disabled={starting}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 disabled:opacity-60 text-navy-950 font-semibold text-xs transition-colors"
        >
          {starting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          {starting ? 'Running Agents…' : 'Start Investigation'}
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* List */}
        <SectionCard title={`Investigations (${investigations.length})`} className="lg:col-span-1">
          {investigations.length === 0 ? (
            <EmptyState
              icon={SearchCode}
              title="No investigations run yet"
              description="Click 'Start Investigation' to execute all 4 LangGraph agents."
            />
          ) : (
            <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
              {investigations.map((inv) => {
                const isSel = selected?.investigation_id === inv.investigation_id;
                return (
                  <button
                    key={inv.investigation_id}
                    onClick={() => setSelected(inv)}
                    className={`w-full text-left p-3 rounded-lg border transition-colors ${
                      isSel
                        ? 'bg-cyan-500/10 border-cyan-500/50'
                        : 'bg-navy-900/70 border-navy-700/60 hover:border-navy-500'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs text-cyan-300">{inv.investigation_id}</span>
                      <SourceBadge source={inv.data_source} />
                    </div>
                    <p className="text-xs text-slate-200 mt-1 line-clamp-2 font-medium">
                      {inv.diagnosis?.root_cause_hypothesis || inv.trigger_reason}
                    </p>
                    <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1.5">
                      <span className="uppercase">{inv.status}</span>
                      <span>{formatDateTime(inv.created_at)}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </SectionCard>

        {/* Details & Timeline */}
        <div className="lg:col-span-2 space-y-4">
          {!selected ? (
            <SectionCard title="Investigation Detail">
              <EmptyState icon={SearchCode} title="Select an investigation" description="Choose a run from the left or start a new workflow." />
            </SectionCard>
          ) : (
            <>
              <SectionCard
                title={`Investigation ${selected.investigation_id}`}
                subtitle={selected.trigger_reason}
                action={
                  <Link
                    to={`/rca?id=${encodeURIComponent(selected.investigation_id)}`}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-cyan-500/15 border border-cyan-500/40 text-xs text-cyan-200 hover:bg-cyan-500/25"
                  >
                    Open RCA <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                }
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
                  {(selected.agent_traces || []).map((tr) => (
                    <div key={tr.agent_name} className="p-3 rounded-lg bg-navy-900 border border-navy-700/70">
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-[11px] font-semibold text-slate-200">{tr.agent_name}</span>
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                      </div>
                      <div className="text-[10px] font-mono text-slate-400 mt-1">
                        {tr.duration_ms != null ? `${tr.duration_ms.toFixed(1)} ms` : 'done'}
                      </div>
                      <p className="text-[11px] text-slate-400 mt-1.5 line-clamp-2">{tr.output_summary}</p>
                    </div>
                  ))}
                </div>

                {selected.diagnosis && (
                  <div className="p-4 rounded-lg bg-navy-900/90 border border-cyan-500/30 space-y-2">
                    <div className="flex items-center flex-wrap gap-2">
                      <SeverityBadge level={selected.diagnosis.severity} />
                      <EngineBadge engine={selected.diagnosis.reasoning_engine} />
                      <span className="text-xs font-mono text-cyan-300">
                        Confidence: {selected.diagnosis.confidence.score}% ({selected.diagnosis.confidence.verdict})
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-white">{selected.diagnosis.root_cause_hypothesis}</p>
                    <p className="text-xs text-slate-300 leading-relaxed">{selected.diagnosis.explanation}</p>
                  </div>
                )}
              </SectionCard>

              <SectionCard title="Chronological Investigation Timeline" subtitle={`${selected.timeline?.length || 0} traceable event(s)`}>
                <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                  {(selected.timeline || []).map((ev) => (
                    <div key={ev.event_id} className="flex gap-3 items-start p-2.5 rounded-lg bg-navy-900/60 border border-navy-700/50">
                      <Clock className="w-3.5 h-3.5 text-cyan-400 mt-0.5 shrink-0" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <span className="text-xs font-medium text-slate-100">{ev.title}</span>
                          <span className="text-[10px] font-mono text-slate-500">{formatDateTime(ev.timestamp)}</span>
                        </div>
                        <div className="text-[10px] text-cyan-400/90 mt-0.5">{ev.agent} · {ev.event_type}</div>
                        <p className="text-xs text-slate-400 mt-1">{ev.details}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </SectionCard>
            </>
          )}
        </div>
      </div>

      {/* Read-Only Audit Trail */}
      <SectionCard
        title="Read-Only Security Audit Trail"
        subtitle="Immutable log verifying zero destructive or mutating actions on monitored systems"
        action={<ShieldCheck className="w-4 h-4 text-emerald-400" />}
      >
        <div tabIndex={0} role="region" aria-label="Security audit trail" className="table-wrapper">
          <table className="sentrix-table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((lg) => (
                <tr key={lg.audit_id}>
                  <td className="font-mono text-[11px] text-slate-400 whitespace-nowrap">{formatDateTime(lg.timestamp)}</td>
                  <td className="font-mono text-xs text-cyan-300">{lg.actor}</td>
                  <td className="text-xs font-medium">{lg.action}</td>
                  <td className="font-mono text-xs text-slate-300">{lg.resource}</td>
                  <td><SourceBadge source={lg.access_mode === 'ISOLATED_SIMULATION' ? 'SIMULATED' : 'REAL'} /></td>
                  <td>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                      {lg.status}
                    </span>
                  </td>
                  <td className="text-xs text-slate-400 min-w-[220px]">{lg.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>
    </div>
  );
}
