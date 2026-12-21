import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  RefreshCw,
  SearchCode,
  Server,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { extractErrorMessage, sentrixApi } from '../api/client';
import {
  EmptyState,
  EngineBadge,
  ErrorBanner,
  LoadingState,
  SectionCard,
  SeverityBadge,
  SourceBadge,
  StatCard,
} from '../components/ui';
import { formatDateTime, formatTimeShort } from '../utils/format';

const CHART_TOOLTIP_STYLE = {
  backgroundColor: '#0e192e',
  border: '1px solid #27406b',
  borderRadius: '8px',
  fontSize: '13px',
  color: '#e2e8f0',
};

export default function OverviewPage() {
  const [current, setCurrent] = useState(null);
  const [history, setHistory] = useState([]);
  const [anomalies, setAnomalies] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [investigations, setInvestigations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadData = useCallback(async () => {
    try {
      const [cur, hist, ano, inc, inv] = await Promise.all([
        sentrixApi.getCurrentMetrics(),
        sentrixApi.getMetricsHistory('15m', 30),
        sentrixApi.getAnomalies(),
        sentrixApi.getIncidents(),
        sentrixApi.getInvestigations(),
      ]);
      setCurrent(cur);
      setHistory(
        (hist.points || []).map((p) => ({
          ...p,
          time: formatTimeShort(p.timestamp),
          errorRatePct: Number((p.http_error_rate * 100).toFixed(2)),
        }))
      );
      setAnomalies(ano.anomalies || []);
      setIncidents(inc.incidents || []);
      setInvestigations(inv.investigations || []);
      setError('');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 5000);
    return () => clearInterval(timer);
  }, [loadData]);

  if (loading) return <LoadingState message="Connecting to SentriX AI observability engine…" />;

  const services = current?.services || [];
  const healthyCount = services.filter((s) => s.status === 'healthy').length;
  const degradedServices = services.filter((s) => s.status === 'critical' || s.status === 'degraded');
  const offlineServices = services.filter((s) => s.status === 'unknown');

  const activeAnomaliesList = anomalies.filter((a) => a.status !== 'resolved');
  const activeAnomalies = activeAnomaliesList.length;
  const realAnomalies = activeAnomaliesList.filter((a) => a.data_source !== 'SIMULATED').length;
  const simAnomalies = activeAnomaliesList.length - realAnomalies;

  const criticalIncidentsList = incidents.filter((i) => i.severity === 'Critical' || i.severity === 'High');
  const criticalIncidents = criticalIncidentsList.length;
  const realIncidents = incidents.filter((i) => i.data_source !== 'SIMULATED').length;
  const simIncidents = incidents.length - realIncidents;

  const realInvestigations = investigations.filter((i) => i.data_source !== 'SIMULATED').length;
  const simInvestigations = investigations.length - realInvestigations;

  const snap = current?.snapshot;
  const overallHealth =
    services.some((s) => s.status === 'critical')
      ? 'Degraded (Critical)'
      : services.some((s) => s.status === 'degraded')
        ? 'Degraded'
        : 'Healthy';

  const SourceSplit = ({ real, sim, extra }) => (
    <div className="flex flex-wrap items-center gap-1.5 mt-0.5">
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-[11px] font-mono text-emerald-300">
        {real} REAL
      </span>
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-fuchsia-500/15 border border-fuchsia-500/35 text-[11px] font-mono text-fuchsia-300">
        {sim} SIM
      </span>
      {extra && <span className="text-xs text-slate-400">{extra}</span>}
    </div>
  );

  return (
    <div className="space-y-7 w-full min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white tracking-tight">Overview Dashboard</h1>
          <p className="text-sm text-slate-300/90 mt-1">
            {current?.data_source_note || 'Live read-only telemetry summary'}
          </p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <SourceBadge source={snap?.data_source || 'REAL'} />
          <span className="text-xs font-mono text-slate-300">
            Updated {formatTimeShort(current?.collected_at)}
          </span>
          <button
            onClick={loadData}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-navy-800 hover:bg-navy-700 border border-navy-600 text-[13px] font-medium text-slate-100 transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {/* Actual Degraded / Critical Service Attribution */}
      {degradedServices.length > 0 && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="p-1.5 rounded-lg bg-amber-500/20 border border-amber-500/40 text-amber-300">
                <AlertTriangle className="w-4 h-4" />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-amber-100">
                  System Health: {overallHealth}
                </h2>
                <p className="text-[13px] text-amber-200/80">
                  Driven by {degradedServices.length} active degraded or critical service signal{degradedServices.length > 1 ? 's' : ''}.
                </p>
              </div>
            </div>
            {offlineServices.length > 0 && (
              <span className="px-2.5 py-1 rounded-md bg-navy-900/80 border border-navy-600 text-xs text-slate-300">
                Optional offline: <span className="font-mono text-slate-200">{offlineServices.map((s) => s.name).join(', ')}</span>
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {degradedServices.map((svc) => (
              <div
                key={svc.service_id}
                className="p-3.5 rounded-lg bg-navy-900/95 border border-amber-500/30 flex flex-col gap-2"
              >
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="font-mono text-sm font-semibold text-white">{svc.name}</span>
                  <div className="flex items-center gap-2">
                    <SeverityBadge level={svc.status} />
                    <SourceBadge source={svc.source} />
                  </div>
                </div>
                <p className="text-[13px] text-slate-300">{svc.details}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-4">
        <StatCard
          label="Monitored Services"
          value={services.length}
          subtext={offlineServices.length > 0 ? `${offlineServices.length} optional offline` : 'All reporting'}
          icon={Server}
          tone="blue"
        />
        <StatCard
          label="Healthy Services"
          value={`${healthyCount}/${services.length}`}
          subtext={current?.prometheus_connected ? 'Prometheus linked' : 'Local psutil active'}
          icon={CheckCircle2}
          tone={healthyCount === services.length ? 'emerald' : 'amber'}
        />
        <StatCard
          label="Active Anomalies"
          value={activeAnomalies}
          subtext={<SourceSplit real={realAnomalies} sim={simAnomalies} />}
          icon={AlertOctagon}
          tone={activeAnomalies > 0 ? 'amber' : 'emerald'}
        />
        <StatCard
          label="High/Critical Incidents"
          value={criticalIncidents}
          subtext={<SourceSplit real={realIncidents} sim={simIncidents} extra={`${incidents.length} total`} />}
          icon={Activity}
          tone={criticalIncidents > 0 ? 'rose' : 'emerald'}
        />
        <StatCard
          label="Investigations"
          value={investigations.length}
          subtext={<SourceSplit real={realInvestigations} sim={simInvestigations} />}
          icon={SearchCode}
          tone="cyan"
        />
        <StatCard
          label="System Health"
          value={overallHealth.startsWith('Degraded') ? 'Degraded' : 'Healthy'}
          subtext={degradedServices.length > 0 ? degradedServices.map((s) => s.name).join(', ') : 'No degraded services'}
          icon={Cpu}
          tone={overallHealth.startsWith('Degraded') ? 'rose' : 'emerald'}
        />
      </div>

      {/* Primary Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard
          title="CPU & Memory Utilization"
          subtitle="Rolling utilization trend (%)"
          action={<SourceBadge source={snap?.host_source || 'REAL'} />}
        >
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2f50" />
                <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Area type="monotone" dataKey="cpu_percent" name="CPU %" stroke="#22d3ee" fill="#22d3ee" fillOpacity={0.14} strokeWidth={2.2} />
                <Area type="monotone" dataKey="memory_percent" name="Memory %" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.12} strokeWidth={2.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </SectionCard>

        <SectionCard
          title="API & Database Response Time"
          subtitle="Latency in milliseconds (ms)"
          action={<SourceBadge source={snap?.data_source || 'REAL'} />}
        >
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2f50" />
                <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Line type="monotone" dataKey="api_latency_ms" name="API ms" stroke="#22d3ee" strokeWidth={2.2} dot={false} />
                <Line type="monotone" dataKey="db_latency_ms" name="DB ms" stroke="#f59e0b" strokeWidth={2.2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </SectionCard>

        <SectionCard title="HTTP Request Rate" subtitle="Requests per collection window">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2f50" />
                <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Area type="monotone" dataKey="http_request_count" name="Requests" stroke="#6366f1" fill="#6366f1" fillOpacity={0.16} strokeWidth={2.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </SectionCard>

        <SectionCard title="HTTP Error Rate" subtitle="5xx error percentage (%)">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2f50" />
                <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Area type="monotone" dataKey="errorRatePct" name="Error %" stroke="#f43f5e" fill="#f43f5e" fillOpacity={0.16} strokeWidth={2.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </SectionCard>
      </div>

      {/* Recent Alerts & Recent Investigations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <SectionCard
          title="Recent Anomalies"
          subtitle="Latest signals flagged by threshold & ML detection"
          action={
            <Link to="/anomalies" className="text-[13px] font-medium text-cyan-400 hover:text-cyan-300 inline-flex items-center gap-1">
              View all <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          }
        >
          {anomalies.length === 0 ? (
            <EmptyState
              icon={CheckCircle2}
              title="No active anomalies"
              description="All 8 monitored metrics are operating within baseline tolerances. Try triggering a controlled scenario in Incident Simulator."
            />
          ) : (
            <div className="space-y-3">
              {anomalies.slice(0, 5).map((a) => (
                <div key={a.anomaly_id} className="p-4 rounded-lg bg-navy-900/75 border border-navy-700/60 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <SeverityBadge level={a.severity} />
                      <span className="text-sm font-mono font-medium text-slate-100">{a.metric_name}</span>
                      <SourceBadge source={a.data_source} />
                    </div>
                    <p className="text-[13px] text-slate-300 mt-1.5 leading-relaxed line-clamp-2">{a.explanation}</p>
                  </div>
                  <span className="text-xs font-mono text-slate-400 shrink-0">{formatTimeShort(a.detected_at)}</span>
                </div>
              ))}
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Recent Investigations"
          subtitle="Multi-agent root cause investigations"
          action={
            <Link to="/investigations" className="text-[13px] font-medium text-cyan-400 hover:text-cyan-300 inline-flex items-center gap-1">
              Open Center <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          }
        >
          {investigations.length === 0 ? (
            <EmptyState
              icon={SearchCode}
              title="No investigations yet"
              description="Launch a read-only multi-agent investigation from the Investigation Center."
            />
          ) : (
            <div className="space-y-3">
              {investigations.slice(0, 5).map((inv) => (
                <Link
                  key={inv.investigation_id}
                  to={`/rca?id=${encodeURIComponent(inv.investigation_id)}`}
                  className="block p-4 rounded-lg bg-navy-900/75 border border-navy-700/60 hover:border-cyan-500/40 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <span className="text-[13px] font-mono font-medium text-cyan-300">{inv.investigation_id}</span>
                    <div className="flex items-center gap-2">
                      {inv.diagnosis && <EngineBadge engine={inv.diagnosis.reasoning_engine} />}
                      <SourceBadge source={inv.data_source} />
                    </div>
                  </div>
                  <p className="text-sm text-slate-100 mt-2 font-medium leading-snug">
                    {inv.diagnosis?.root_cause_hypothesis || inv.trigger_reason}
                  </p>
                  <div className="text-xs text-slate-300/90 mt-2 flex items-center justify-between">
                    <span>Confidence: <span className="font-mono text-cyan-300">{inv.diagnosis?.confidence?.score ?? 0}%</span></span>
                    <span className="font-mono text-slate-400">{formatDateTime(inv.created_at)}</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
