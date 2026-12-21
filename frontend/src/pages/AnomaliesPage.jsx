import React, { useCallback, useEffect, useState } from 'react';
import { AlertOctagon, Filter, RefreshCw } from 'lucide-react';
import { extractErrorMessage, sentrixApi } from '../api/client';
import { EmptyState, ErrorBanner, LoadingState, SectionCard, SeverityBadge, SourceBadge } from '../components/ui';
import { formatDateTime, formatMetricValue } from '../utils/format';

export default function AnomaliesPage() {
  const [anomalies, setAnomalies] = useState([]);
  const [baselines, setBaselines] = useState([]);
  const [severity, setSeverity] = useState('');
  const [status, setStatus] = useState('');
  const [metric, setMetric] = useState('');
  const [date, setDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async (scanNow = false) => {
    try {
      const data = await sentrixApi.getAnomalies({
        ...(severity ? { severity } : {}),
        ...(status ? { status } : {}),
        ...(metric ? { metric } : {}),
        ...(date ? { date } : {}),
        ...(scanNow ? { scan_now: true } : {}),
      });
      setAnomalies(data.anomalies || []);
      setBaselines(data.baselines || []);
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [severity, status, metric, date]);

  useEffect(() => {
    load(false);
  }, [load]);

  if (loading) return <LoadingState message="Evaluating anomaly detection history…" />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Anomaly Detection</h1>
          <p className="text-xs text-slate-400 mt-1">
            Hybrid detection combining configurable threshold rules, rolling z-score baselines, and Scikit-learn Isolation Forest.
          </p>
        </div>
        <button
          onClick={() => load(true)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-xs font-medium text-cyan-200"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Run Live Scan
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => load(false)} />}

      <SectionCard title="Filter Detections" action={<Filter className="w-4 h-4 text-slate-400" />}>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            aria-label="Filter by severity"
            className="bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-xs text-slate-200"
          >
            <option value="">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>

          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="Filter by status"
            className="bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-xs text-slate-200"
          >
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="investigating">Investigating</option>
            <option value="resolved">Resolved</option>
          </select>

          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
            aria-label="Filter by metric"
            className="bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-xs text-slate-200"
          >
            <option value="">All Metrics</option>
            <option value="cpu_percent">cpu_percent</option>
            <option value="memory_percent">memory_percent</option>
            <option value="api_latency_ms">api_latency_ms</option>
            <option value="db_latency_ms">db_latency_ms</option>
            <option value="http_error_rate">http_error_rate</option>
            <option value="http_error_count">http_error_count</option>
            <option value="service_availability">service_availability</option>
          </select>

          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            aria-label="Filter by UTC date"
            className="bg-navy-900 border border-navy-600 rounded-lg px-3 py-2 text-xs text-slate-200"
          />
        </div>
      </SectionCard>

      <SectionCard title={`Detected Anomalies (${anomalies.length})`} subtitle="Distinguishes deterministic threshold breaches from ML Isolation Forest anomalies">
        {anomalies.length === 0 ? (
          <EmptyState
            icon={AlertOctagon}
            title="No matching anomalies"
            description="No detections match the current filters. Run a live scan or trigger a scenario in Incident Simulator."
          />
        ) : (
          <div tabIndex={0} role="region" aria-label="Detected anomalies table" className="table-wrapper">
            <table className="sentrix-table">
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Metric</th>
                  <th>Observed</th>
                  <th>Baseline</th>
                  <th>Method</th>
                  <th>Score</th>
                  <th>Source</th>
                  <th>Detected At</th>
                  <th>Explanation</th>
                </tr>
              </thead>
              <tbody>
                {anomalies.map((a) => (
                  <tr key={a.anomaly_id}>
                    <td><SeverityBadge level={a.severity} /></td>
                    <td className="font-mono text-xs text-white">
                      {a.metric_name}
                      <div className="text-[10px] text-slate-500">{a.service_name}</div>
                    </td>
                    <td className="font-mono text-xs text-rose-200">{formatMetricValue(a.metric_name, a.observed_value)}</td>
                    <td className="font-mono text-xs text-slate-400">{formatMetricValue(a.metric_name, a.baseline_value)}</td>
                    <td>
                      <span className="px-2 py-0.5 rounded bg-navy-800 border border-navy-600 text-[10px] font-mono text-cyan-200">
                        {a.detection_method}
                      </span>
                    </td>
                    <td className="font-mono text-xs">{(a.anomaly_score * 100).toFixed(0)}%</td>
                    <td><SourceBadge source={a.data_source} /></td>
                    <td className="font-mono text-[11px] text-slate-400 whitespace-nowrap">{formatDateTime(a.detected_at)}</td>
                    <td className="text-xs text-slate-300 min-w-[240px]">{a.explanation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>

      <SectionCard title="Rolling Statistical Baselines" subtitle="Computed from historical observations to prevent alert fatigue">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {baselines.map((b) => (
            <div key={b.metric_name} className="p-3 rounded-lg bg-navy-900/70 border border-navy-700/60">
              <div className="text-[11px] font-mono text-cyan-300">{b.metric_name}</div>
              <div className="text-base font-semibold text-white mt-1">{formatMetricValue(b.metric_name, b.mean)}</div>
              <div className="text-[11px] text-slate-400 mt-1">
                σ = {b.std.toFixed(3)} · n = {b.sample_count}
              </div>
            </div>
          ))}
        </div>
      </SectionCard>
    </div>
  );
}
