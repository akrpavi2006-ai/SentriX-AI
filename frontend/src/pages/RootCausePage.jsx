import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { CheckCircle2, GitBranch, Info, XCircle } from 'lucide-react';
import { extractErrorMessage, sentrixApi } from '../api/client';
import CorrelationGraph from '../components/CorrelationGraph';
import {
  EmptyState,
  EngineBadge,
  ErrorBanner,
  InfoCallout,
  LoadingState,
  SectionCard,
  SeverityBadge,
  SourceBadge,
} from '../components/ui';
import { formatDateTime } from '../utils/format';

export default function RootCausePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [investigations, setInvestigations] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const data = await sentrixApi.getInvestigations();
      const list = data.investigations || [];
      setInvestigations(list);
      const qId = searchParams.get('id');
      const match = qId ? list.find((i) => i.investigation_id === qId) : list[0];
      setSelected(match || list[0] || null);
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [searchParams]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <LoadingState message="Loading root cause analysis…" />;

  const diag = selected?.diagnosis;
  const conf = diag?.confidence;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Root Cause Analysis</h1>
          <p className="text-xs text-slate-400 mt-1">
            Evidence-grounded hypotheses, transparent deterministic confidence scoring, and correlation graph.
          </p>
        </div>
        {investigations.length > 0 && (
          <select
            value={selected?.investigation_id || ''}
            onChange={(e) => {
              const id = e.target.value;
              setSearchParams({ id });
              setSelected(investigations.find((i) => i.investigation_id === id) || null);
            }}
            aria-label="Select investigation"
            className="bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-xs text-slate-200 font-mono"
          >
            {investigations.map((i) => (
              <option key={i.investigation_id} value={i.investigation_id}>
                {i.investigation_id} — {i.diagnosis?.confidence?.score ?? 0}% ({i.data_source})
              </option>
            ))}
          </select>
        )}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {!selected || !diag ? (
        <SectionCard title="No Diagnosis Available">
          <EmptyState
            icon={GitBranch}
            title="No investigation reports yet"
            description="Run an investigation in the Investigation Center (optionally after starting a scenario in Incident Simulator)."
          />
        </SectionCard>
      ) : (
        <>
          <SectionCard
            title="Root Cause Hypothesis"
            subtitle={`Investigation ${selected.investigation_id}${selected.simulation_run_id ? ` · Run ${selected.simulation_run_id}` : ''} · Generated ${formatDateTime(diag.generated_at)}`}
            action={
              <div className="flex items-center gap-2 flex-wrap">
                <SeverityBadge level={diag.severity} />
                <EngineBadge engine={diag.reasoning_engine} />
                <SourceBadge source={selected.data_source} />
              </div>
            }
          >
            <div className="space-y-4">
              <div className="text-lg font-semibold text-white">{diag.root_cause_hypothesis}</div>
              <p className="text-sm text-slate-300 leading-relaxed">{diag.explanation}</p>
              {diag.reasoning_engine === 'RULE_BASED_FALLBACK' && diag.fallback_reason && (
                <InfoCallout icon={Info} title="Honest Provenance Notice — Rule-Based Fallback Active" tone="amber">
                  This diagnosis was produced by the deterministic SentriX fallback engine (not Gemini). Reason:{' '}
                  {diag.fallback_reason}
                </InfoCallout>
              )}
            </div>
          </SectionCard>

          {/* Transparent Confidence Scoring */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <SectionCard title="Confidence Score" subtitle="Computed independently of Gemini">
              <div className="flex items-baseline gap-2">
                <span className="text-4xl font-bold text-cyan-300">{conf.score.toFixed(1)}</span>
                <span className="text-sm text-slate-400">/ 100</span>
              </div>
              <div className="text-xs font-medium text-slate-200 mt-1">{conf.verdict}</div>
              <div className="mt-4 h-2.5 rounded-full bg-navy-800 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-cyan-500 to-blue-500"
                  style={{ width: `${Math.min(100, conf.score)}%` }}
                />
              </div>
              <p className="text-[11px] text-slate-400 mt-3">{conf.methodology_note}</p>
            </SectionCard>

            <SectionCard title="Pillar Breakdown" subtitle="40% Metric · 35% Log · 25% Correlation">
              <div className="space-y-3 text-xs">
                {[
                  ['Metric Evidence', conf.metric_component, `${Math.round(conf.weights.metrics * 100)}% wt`],
                  ['Log Evidence', conf.log_component, `${Math.round(conf.weights.logs * 100)}% wt`],
                  ['Temporal & Correlation', conf.correlation_component, `${Math.round(conf.weights.correlation * 100)}% wt`],
                ].map(([label, val, wt]) => (
                  <div key={label}>
                    <div className="flex justify-between mb-1">
                      <span className="text-slate-300">{label} <span className="text-slate-500">({wt})</span></span>
                      <span className="font-mono text-cyan-300">{val.toFixed(0)}/100</span>
                    </div>
                    <div className="h-2 rounded-full bg-navy-800 overflow-hidden">
                      <div className="h-full bg-cyan-400/80" style={{ width: `${Math.min(100, val)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </SectionCard>

            <SectionCard title="Evidence Coverage" subtitle="Observability pillar completeness">
              <div className="flex items-baseline gap-2">
                <span className="text-4xl font-bold text-emerald-300">{conf.evidence_coverage.toFixed(0)}%</span>
              </div>
              <div className="grid grid-cols-2 gap-2 mt-3 text-xs">
                <div className="p-2 rounded bg-navy-900 border border-navy-700/70">
                  <div className="text-slate-400">Supporting</div>
                  <div className="text-base font-semibold text-emerald-300">{conf.supporting_count}</div>
                </div>
                <div className="p-2 rounded bg-navy-900 border border-navy-700/70">
                  <div className="text-slate-400">Contradicting</div>
                  <div className="text-base font-semibold text-rose-300">{conf.contradicting_count}</div>
                </div>
              </div>
              {conf.missing_evidence?.length > 0 && (
                <ul className="mt-3 text-[11px] text-amber-300 space-y-1 list-disc pl-4">
                  {conf.missing_evidence.map((m, i) => <li key={i}>{m}</li>)}
                </ul>
              )}
            </SectionCard>
          </div>

          <SectionCard title="Correlation Graph" subtitle="Dependency & temporal alignment between suspected causes and symptoms">
            <CorrelationGraph correlation={selected.correlation} />
          </SectionCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SectionCard title={`Supporting Evidence (${diag.supporting_evidence?.length || 0})`}>
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {(diag.supporting_evidence || []).map((ev) => (
                  <div key={ev.evidence_id} className="p-2.5 rounded-lg bg-navy-900/70 border border-emerald-500/25 flex gap-2.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                    <div className="text-xs">
                      <div className="font-mono text-cyan-300">{ev.evidence_id} · {ev.category} · {ev.source}</div>
                      <div className="text-slate-300 mt-0.5">{ev.summary}</div>
                    </div>
                  </div>
                ))}
              </div>
            </SectionCard>

            <SectionCard title={`Contradicting Evidence (${diag.contradicting_evidence?.length || 0})`}>
              {(diag.contradicting_evidence || []).length === 0 ? (
                <p className="text-xs text-slate-400">No contradicting observations recorded.</p>
              ) : (
                <div className="space-y-2">
                  {diag.contradicting_evidence.map((ev) => (
                    <div key={ev.evidence_id} className="p-2.5 rounded-lg bg-navy-900/70 border border-rose-500/30 flex gap-2.5">
                      <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                      <div className="text-xs text-slate-300">{ev.summary}</div>
                    </div>
                  ))}
                </div>
              )}
            </SectionCard>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SectionCard title="Alternative Hypotheses">
              <ul className="space-y-1.5 text-xs text-slate-300 list-disc pl-5">
                {(diag.alternative_hypotheses || []).map((h, i) => <li key={i}>{h}</li>)}
              </ul>
            </SectionCard>
            <SectionCard title="Recommended Safe Investigation Steps (Read-Only)">
              <ul className="space-y-1.5 text-xs text-slate-300 list-disc pl-5">
                {(diag.recommended_next_steps || []).map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </SectionCard>
          </div>
        </>
      )}
    </div>
  );
}
