import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, FileText, Printer } from 'lucide-react';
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
import { downloadJsonFile, formatDateTime } from '../utils/format';

export default function ReportsPage() {
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const data = await sentrixApi.getReports();
      setReports(data.reports || []);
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

  if (loading) return <LoadingState message="Loading investigation reports…" />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 no-print">
        <div>
          <h1 className="text-xl font-semibold text-white">Reports & History</h1>
          <p className="text-xs text-slate-400 mt-1">
            Persistent SQLite history of completed investigations with JSON export and print-to-PDF support.
          </p>
        </div>
        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 border border-navy-600 text-xs text-slate-200"
        >
          <Printer className="w-3.5 h-3.5" /> Export PDF (Print)
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <SectionCard title={`Investigation Reports (${reports.length})`}>
        {reports.length === 0 ? (
          <EmptyState
            icon={FileText}
            title="No reports saved yet"
            description="Complete an investigation to automatically persist an auditable report."
          />
        ) : (
          <div tabIndex={0} role="region" aria-label="Investigation reports table" className="table-wrapper">
            <table className="sentrix-table">
              <thead>
                <tr>
                  <th>Report ID</th>
                  <th>Severity</th>
                  <th>Root Cause Summary</th>
                  <th>Confidence</th>
                  <th>Coverage</th>
                  <th>Engine</th>
                  <th>Source</th>
                  <th>Created</th>
                  <th className="no-print">Actions</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((rep) => (
                  <tr key={rep.report_id}>
                    <td className="font-mono text-xs text-cyan-300">{rep.report_id}</td>
                    <td><SeverityBadge level={rep.severity} /></td>
                    <td className="text-xs text-slate-200 max-w-xs">{rep.root_cause_hypothesis}</td>
                    <td className="font-mono text-xs text-cyan-200">{rep.confidence_score.toFixed(1)}%</td>
                    <td className="font-mono text-xs text-emerald-300">{rep.evidence_coverage.toFixed(0)}%</td>
                    <td><EngineBadge engine={rep.reasoning_engine} /></td>
                    <td><SourceBadge source={rep.data_source} /></td>
                    <td className="font-mono text-[11px] text-slate-400 whitespace-nowrap">{formatDateTime(rep.created_at)}</td>
                    <td className="no-print whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <Link
                          to={`/rca?id=${encodeURIComponent(rep.investigation_id)}`}
                          className="text-xs text-cyan-400 hover:text-cyan-300"
                        >
                          View
                        </Link>
                        <button
                          onClick={() => downloadJsonFile(`${rep.report_id}.json`, rep)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-navy-800 hover:bg-navy-700 border border-navy-600 text-[11px] text-slate-200"
                        >
                          <Download className="w-3 h-3" /> JSON
                        </button>
                      </div>
                    </td>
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
