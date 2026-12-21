import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { FlaskConical, Loader2, Play, SearchCode, Square } from 'lucide-react';
import { extractErrorMessage, sentrixApi } from '../api/client';
import { ErrorBanner, InfoCallout, LoadingState, SectionCard, SeverityBadge, SourceBadge } from '../components/ui';
import { formatTimeShort } from '../utils/format';

export default function SimulatorPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useState(null);
  const [scenario, setScenario] = useState('db_timeout');
  const [severity, setSeverity] = useState('High');
  const [busy, setBusy] = useState(false);
  const [investigating, setInvestigating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const s = await sentrixApi.getSimulationStatus();
      setStatus(s);
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [load]);

  const handleStart = async () => {
    setBusy(true);
    setError('');
    try {
      const s = await sentrixApi.startSimulation({ scenario, severity, duration_seconds: 300 });
      setStatus(s);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async () => {
    setBusy(true);
    setError('');
    try {
      const s = await sentrixApi.stopSimulation();
      setStatus(s);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const handleInvestigate = async () => {
    setInvestigating(true);
    setError('');
    try {
      const inv = await sentrixApi.startInvestigation({
        trigger_reason: `Investigating active simulation scenario: ${status?.scenario || scenario}`,
        simulation_run_id: status?.simulation_run_id || null,
      });
      navigate(`/rca?id=${encodeURIComponent(inv.investigation_id)}`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setInvestigating(false);
    }
  };

  if (loading) return <LoadingState message="Loading isolated incident simulator…" />;

  const scenarios = status?.available_scenarios || [];
  const latest = status?.latest_simulated_metrics;
  const logs = status?.recent_generated_logs || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Incident Simulator</h1>
          <p className="text-xs text-slate-400 mt-1">
            Generate controlled, isolated synthetic incidents for hackathon demonstrations.
          </p>
        </div>
        <SourceBadge source={status?.active ? 'SIMULATED' : 'REAL'} />
      </div>

      <InfoCallout icon={FlaskConical} title="Strict Isolation Guarantee" tone="fuchsia">
        {status?.isolation_notice}
      </InfoCallout>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <SectionCard
        title="Simulation Controls"
        subtitle={status?.active ? `Active scenario: ${status.scenario} (${status.severity})` : 'Simulator currently idle'}
      >
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
          <div>
            <label htmlFor="scenario-select" className="block text-xs font-medium text-slate-300 mb-1.5">
              Incident Type
            </label>
            <select
              id="scenario-select"
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="w-full bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-sm text-slate-100"
            >
              {scenarios.map((sc) => (
                <option key={sc.id} value={sc.id}>{sc.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="severity-select" className="block text-xs font-medium text-slate-300 mb-1.5">
              Severity Level
            </label>
            <select
              id="severity-select"
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="w-full bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-sm text-slate-100"
            >
              <option value="Low">Low</option>
              <option value="Medium">Medium</option>
              <option value="High">High</option>
              <option value="Critical">Critical</option>
            </select>
          </div>
          <div className="flex items-end gap-2">
            <button
              onClick={handleStart}
              disabled={busy}
              className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-fuchsia-600 hover:bg-fuchsia-500 disabled:opacity-60 text-white text-xs font-semibold"
            >
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              Start Simulation
            </button>
            <button
              onClick={handleStop}
              disabled={busy || !status?.active}
              className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-navy-800 hover:bg-navy-700 disabled:opacity-40 border border-navy-600 text-slate-200 text-xs font-medium"
            >
              <Square className="w-3.5 h-3.5" /> Stop
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-navy-700/60">
          <div className="text-xs text-slate-400">
            After starting a scenario, trigger the multi-agent pipeline to inspect detection, correlation, and RCA.
          </div>
          <button
            onClick={handleInvestigate}
            disabled={investigating}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 disabled:opacity-60 text-navy-950 font-semibold text-xs"
          >
            {investigating ? <Loader2 className="w-4 h-4 animate-spin" /> : <SearchCode className="w-4 h-4" />}
            {investigating ? 'Investigating…' : 'Trigger Investigation & Open RCA'}
          </button>
        </div>
      </SectionCard>

      {/* Scenario Catalog */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {scenarios.map((sc) => {
          const isCurrent = status?.active && status?.scenario === sc.id;
          return (
            <button
              key={sc.id}
              onClick={() => setScenario(sc.id)}
              className={`text-left sentrix-card p-4 transition-colors ${
                scenario === sc.id ? 'border-fuchsia-500/60' : 'hover:border-navy-500'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-white">{sc.name}</span>
                {isCurrent && <SeverityBadge level={status.severity || 'High'} />}
              </div>
              <p className="text-xs text-slate-400 mt-1.5 leading-relaxed">{sc.description}</p>
              <div className="text-[10px] font-mono text-cyan-400 mt-2">Primary service: {sc.primary_service}</div>
            </button>
          );
        })}
      </div>

      {/* Live Generated Metrics & Logs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SectionCard title="Generated Simulated Metrics" subtitle="Most recent synthetic sample">
          {!latest ? (
            <p className="text-xs text-slate-400">No active simulation metrics. Start a scenario above.</p>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
              {Object.entries(latest)
                .filter(([k]) => !['timestamp', 'scenario', 'severity'].includes(k))
                .map(([k, v]) => (
                  <div key={k} className="p-2.5 rounded-lg bg-navy-900 border border-navy-700/60">
                    <div className="font-mono text-[10px] text-slate-500">{k}</div>
                    <div className="font-mono text-sm text-fuchsia-200 mt-0.5">{String(v)}</div>
                  </div>
                ))}
            </div>
          )}
        </SectionCard>

        <SectionCard title="Generated Simulated Logs" subtitle="Tagged SIMULATED for full transparency">
          {logs.length === 0 ? (
            <p className="text-xs text-slate-400">No synthetic logs generated yet.</p>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1 font-mono text-[11px]">
              {logs.slice().reverse().map((lg) => (
                <div key={lg.log_id} className="p-2 rounded bg-navy-950 border border-navy-700/60">
                  <div className="flex items-center justify-between text-[10px] text-slate-500 mb-0.5">
                    <span className={lg.level === 'ERROR' || lg.level === 'CRITICAL' ? 'text-rose-400' : 'text-amber-300'}>
                      {lg.level} · {lg.service}
                    </span>
                    <span>{formatTimeShort(lg.timestamp)}</span>
                  </div>
                  <div className="text-slate-300">{lg.message}</div>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
