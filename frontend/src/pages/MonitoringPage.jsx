import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Cpu, Database, HardDrive, RefreshCw, ShieldAlert } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { extractErrorMessage, sentrixApi } from '../api/client';
import { ErrorBanner, LoadingState, SectionCard, SeverityBadge, SourceBadge, StatCard } from '../components/ui';
import { formatTimeShort } from '../utils/format';

const RANGES = ['5m', '15m', '30m', '1h', '6h'];

export default function MonitoringPage() {
  const [range, setRange] = useState('15m');
  const [current, setCurrent] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const [cur, hist] = await Promise.all([
        sentrixApi.getCurrentMetrics(),
        sentrixApi.getMetricsHistory(range),
      ]);
      setCurrent(cur);
      setHistory(
        (hist.points || []).map((p) => ({
          ...p,
          time: formatTimeShort(p.timestamp),
          errPct: Number((p.http_error_rate * 100).toFixed(2)),
        }))
      );
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [load]);

  if (loading) return <LoadingState message="Loading live host and service metrics…" />;
  const snap = current?.snapshot;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Live Monitoring</h1>
          <p className="text-xs text-slate-400 mt-1">{current?.data_source_note}</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg bg-navy-900 border border-navy-700 p-0.5">
            {RANGES.map((r) => (
              <button
                key={r}
                onClick={() => setRange(r)}
                className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                  range === r ? 'bg-cyan-500/20 text-cyan-200' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {r}
              </button>
            ))}
          </div>
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 border border-navy-600 text-xs"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <StatCard label="CPU Usage" value={`${snap?.cpu_percent?.toFixed(1) ?? 0}%`} subtext={`Source: ${snap?.host_source}`} icon={Cpu} tone="cyan" />
        <StatCard label="Memory Usage" value={`${snap?.memory_percent?.toFixed(1) ?? 0}%`} subtext={`Source: ${snap?.host_source}`} icon={HardDrive} tone="blue" />
        <StatCard label="API Latency" value={`${snap?.api_latency_ms?.toFixed(0) ?? 0} ms`} subtext={`Source: ${snap?.app_source}`} icon={Activity} tone={snap?.api_latency_ms >= 800 ? 'rose' : 'cyan'} />
        <StatCard label="DB Latency" value={`${snap?.db_latency_ms?.toFixed(0) ?? 0} ms`} subtext={`Source: ${snap?.app_source}`} icon={Database} tone={snap?.db_latency_ms >= 300 ? 'amber' : 'emerald'} />
        <StatCard label="HTTP Requests" value={snap?.http_request_count ?? 0} subtext={`${snap?.http_error_count ?? 0} error(s)`} icon={Activity} tone="blue" />
        <StatCard label="Error Rate" value={`${((snap?.http_error_rate ?? 0) * 100).toFixed(2)}%`} subtext={`Avail: ${((snap?.service_availability ?? 1) * 100).toFixed(1)}%`} icon={ShieldAlert} tone={snap?.http_error_rate >= 0.05 ? 'rose' : 'emerald'} />
      </div>

      <SectionCard
        title="Combined Telemetry Stream"
        subtitle={`Showing ${history.length} observations (range: ${range})`}
        action={<SourceBadge source={snap?.data_source || 'REAL'} />}
      >
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1c2f50" />
              <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
              <YAxis stroke="#64748b" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: '#0e192e', border: '1px solid #27406b', borderRadius: 8, fontSize: 12 }} />
              <Line type="monotone" dataKey="api_latency_ms" name="API Latency (ms)" stroke="#22d3ee" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="db_latency_ms" name="DB Latency (ms)" stroke="#f59e0b" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="cpu_percent" name="CPU (%)" stroke="#3b82f6" strokeWidth={1.8} dot={false} />
              <Line type="monotone" dataKey="memory_percent" name="Memory (%)" stroke="#a78bfa" strokeWidth={1.8} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </SectionCard>

      <SectionCard title="Service Health Matrix" subtitle="Real vs simulated source attribution per service">
        <div tabIndex={0} role="region" aria-label="Service health matrix" className="table-wrapper">
          <table className="sentrix-table">
            <thead>
              <tr>
                <th>Service</th>
                <th>Status</th>
                <th>Availability</th>
                <th>Latency</th>
                <th>Error Rate</th>
                <th>Source</th>
                <th>Details</th>
                <th>Last Checked</th>
              </tr>
            </thead>
            <tbody>
              {(current?.services || []).map((svc) => (
                <tr key={svc.service_id}>
                  <td className="font-mono font-medium text-white">{svc.name}</td>
                  <td><SeverityBadge level={svc.status} /></td>
                  <td className="font-mono">{(svc.availability * 100).toFixed(1)}%</td>
                  <td className="font-mono">{svc.latency_ms != null ? `${svc.latency_ms.toFixed(0)} ms` : '—'}</td>
                  <td className="font-mono">{svc.error_rate != null ? `${(svc.error_rate * 100).toFixed(2)}%` : '—'}</td>
                  <td><SourceBadge source={svc.source} /></td>
                  <td className="text-slate-400 text-xs">{svc.details}</td>
                  <td className="font-mono text-xs text-slate-500">{formatTimeShort(svc.last_checked)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>
    </div>
  );
}
