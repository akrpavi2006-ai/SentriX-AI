import React, { useCallback, useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { extractErrorMessage, sentrixApi } from '../api/client';
import { ErrorBanner, InfoCallout, LoadingState, ReadOnlyBadge, SectionCard, StatusDot } from '../components/ui';

export default function SettingsPage() {
  const [info, setInfo] = useState(null);
  const [promStatus, setPromStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const [sys, prom] = await Promise.all([
        sentrixApi.getInfo(),
        sentrixApi.queryPrometheus('up'),
      ]);
      setInfo(sys);
      setPromStatus(prom);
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

  if (loading) return <LoadingState message="Loading system configuration…" />;

  const thresholds = info?.thresholds || {};
  const weights = info?.confidence_weights || {};
  const sec = info?.security || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Settings & Security Posture</h1>
        <p className="text-xs text-slate-400 mt-1">
          Non-sensitive monitoring, AI connectivity, detection threshold, and read-only boundary configuration.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <InfoCallout icon={ShieldCheck} title="Zero Secrets Exposed" tone="cyan">
        API keys (<code>GEMINI_API_KEY</code>) are read exclusively on the backend from <code>backend/.env</code> and are never transmitted to or displayed in the frontend.
      </InfoCallout>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SectionCard title="Service Connections">
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between p-3 rounded-lg bg-navy-900 border border-navy-700/60">
              <div>
                <div className="font-medium text-white">FastAPI Backend</div>
                <div className="font-mono text-[11px] text-slate-400">{sentrixApi.getBaseUrl()}</div>
              </div>
              <StatusDot ok={Boolean(info)} label={info ? 'Connected' : 'Offline'} />
            </div>
            <div className="flex items-center justify-between p-3 rounded-lg bg-navy-900 border border-navy-700/60">
              <div>
                <div className="font-medium text-white">Prometheus HTTP API</div>
                <div className="font-mono text-[11px] text-slate-400">{info?.prometheus?.url}</div>
              </div>
              <StatusDot ok={Boolean(promStatus?.connected)} label={promStatus?.connected ? 'Connected' : 'Offline (optional)'} />
            </div>
            <div className="flex items-center justify-between p-3 rounded-lg bg-navy-900 border border-navy-700/60">
              <div>
                <div className="font-medium text-white">Google Gemini AI</div>
                <div className="font-mono text-[11px] text-slate-400">Model: {info?.gemini?.model}</div>
              </div>
              <StatusDot
                ok={Boolean(info?.gemini?.configured)}
                label={info?.gemini?.configured ? 'Key Configured' : 'Fallback Mode Active'}
              />
            </div>
          </div>
        </SectionCard>

        <SectionCard title="Confidence Scoring Weights" subtitle="Configurable heuristic weights (not calibrated probabilities)">
          <div className="space-y-3 text-xs">
            {Object.entries(weights).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between p-3 rounded-lg bg-navy-900 border border-navy-700/60">
                <span className="capitalize text-slate-200">{k} Evidence</span>
                <span className="font-mono text-cyan-300">{(Number(v) * 100).toFixed(1)}%</span>
              </div>
            ))}
          </div>
        </SectionCard>
      </div>

      <SectionCard title="Anomaly Detection Thresholds" subtitle="Configured via backend/.env">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
          {Object.entries(thresholds).map(([k, v]) => (
            <div key={k} className="p-3 rounded-lg bg-navy-900 border border-navy-700/60">
              <div className="font-mono text-[10px] text-slate-400">{k}</div>
              <div className="text-sm font-semibold text-white mt-1">{String(v)}</div>
            </div>
          ))}
        </div>
      </SectionCard>

      <SectionCard title="Read-Only Security Allowlist" subtitle="Enforced strictly in backend/app/utils/security.py" action={<ReadOnlyBadge />}>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div>
            <div className="font-semibold text-emerald-300 mb-2">Allowed Agent Tools (Read-Only)</div>
            <div className="flex flex-wrap gap-1.5">
              {(sec.allowed_agent_tools || []).map((t) => (
                <span key={t} className="px-2 py-1 rounded bg-emerald-500/10 border border-emerald-500/30 font-mono text-[10px] text-emerald-200">
                  {t}
                </span>
              ))}
            </div>
          </div>
          <div>
            <div className="font-semibold text-rose-300 mb-2">Blocked Action Categories</div>
            <div className="flex flex-wrap gap-1.5">
              {(sec.blocked_action_categories || []).map((t) => (
                <span key={t} className="px-2 py-1 rounded bg-rose-500/10 border border-rose-500/30 font-mono text-[10px] text-rose-200">
                  {t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </SectionCard>
    </div>
  );
}
