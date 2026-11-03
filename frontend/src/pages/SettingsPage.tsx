import React from 'react'
import { Shield, Database, Activity, ShieldCheck, User as UserIcon, Clock, CheckCircle2, XCircle, AlertTriangle } from 'lucide-react'
import { Card } from '@/components/common/Card'
import { useQuery } from '@tanstack/react-query'
import { healthApi } from '@/services/api'
import { authApi } from '@/services/api/auth'
import { useAuthStore } from '@/stores/useAuthStore'
import { AuditLog } from '@/types'

/** Status badge colours for audit log entries */
const auditStatusConfig: Record<string, { label: string; icon: React.ReactNode; cls: string }> = {
  SUCCESS: {
    label: 'SUCCESS',
    icon: <CheckCircle2 className="w-3 h-3" />,
    cls: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
  },
  FAILURE: {
    label: 'FAILURE',
    icon: <XCircle className="w-3 h-3" />,
    cls: 'text-rose-400 bg-rose-500/10 border-rose-500/20',
  },
  WARNING: {
    label: 'WARNING',
    icon: <AlertTriangle className="w-3 h-3" />,
    cls: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
  },
}

/** Role badge styling */
const roleBadge: Record<string, string> = {
  admin: 'text-cyan-300 bg-cyan-500/10 border-cyan-500/25',
  operator: 'text-blue-300 bg-blue-500/10 border-blue-500/25',
  viewer: 'text-slate-300 bg-slate-500/10 border-slate-500/25',
}

export const SettingsPage: React.FC = () => {
  const { data: health, isLoading } = useQuery({
    queryKey: ['health'],
    queryFn: healthApi.check,
  })

  const { user } = useAuthStore()
  const isAdmin = user?.role === 'admin'

  const { data: auditData, isLoading: auditLoading } = useQuery({
    queryKey: ['audit-logs', 'settings'],
    queryFn: () => authApi.auditLogs({ limit: 10 }),
    enabled: isAdmin,
  })

  return (
    <div className="p-8 space-y-6 max-w-5xl mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold font-mono tracking-tight text-white flex items-center gap-3">
          NOC System Configuration
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Backend API connections, telemetry pipeline settings, and database status.
        </p>
      </div>

      {/* Service Health Card */}
      <Card className="space-y-4">
        <h3 className="font-mono font-bold text-sm text-white flex items-center gap-2">
          <Activity className="w-4 h-4 text-cyan-400" />
          Microservice Topology Status
        </h3>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
          <div className="p-4 rounded-xl bg-surface-900 border border-white/10 space-y-2">
            <div className="flex items-center justify-between text-xs font-mono text-slate-400">
              <span>FastAPI Backend</span>
              <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
            </div>
            <div className="font-mono text-base font-bold text-white">Port 8000</div>
            <div className="text-[11px] font-mono text-emerald-400">
              {health?.status === 'healthy' ? 'Status: ONLINE' : 'Status: CONNECTING'}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-surface-900 border border-white/10 space-y-2">
            <div className="flex items-center justify-between text-xs font-mono text-slate-400">
              <span>MySQL Database</span>
              <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
            </div>
            <div className="font-mono text-base font-bold text-white">Port 3306</div>
            <div className="text-[11px] font-mono text-emerald-400">
              {health?.database === 'connected' ? 'aiomysql: CONNECTED' : 'UNREACHABLE'}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-surface-900 border border-white/10 space-y-2">
            <div className="flex items-center justify-between text-xs font-mono text-slate-400">
              <span>Collector Layer</span>
              <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
            </div>
            <div className="font-mono text-base font-bold text-white">Port 8100</div>
            <div className="text-[11px] font-mono text-emerald-400">Normalizing & Forwarding</div>
          </div>
        </div>
      </Card>

      {/* Telemetry Architecture Specs */}
      <Card className="space-y-4">
        <h3 className="font-mono font-bold text-sm text-white flex items-center gap-2">
          <Database className="w-4 h-4 text-purple-400" />
          Telemetry Pipeline Specifications
        </h3>

        <div className="space-y-3 text-xs font-mono text-slate-300">
          <div className="flex items-center justify-between py-2 border-b border-white/[0.06]">
            <span className="text-slate-400">Ingest Path:</span>
            <span className="text-cyan-400">Simulator (or Network) → Collector :8100 → Backend :8000/api/v1/telemetry/ingest</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-white/[0.06]">
            <span className="text-slate-400">Database Engine:</span>
            <span className="text-slate-200">MySQL 8.0 (Pure SQL, Zero-ORM aiomysql pool)</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-white/[0.06]">
            <span className="text-slate-400">Anomaly Scoring Formula:</span>
            <span className="text-slate-200">Rolling Z-score + Drop/Error Impact Weights (dynamic threshold &gt; 3.0σ)</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-white/[0.06]">
            <span className="text-slate-400">RAG Context Engine:</span>
            <span className="text-slate-200">In-memory real-time prompt augmentation with live MySQL state</span>
          </div>
        </div>
      </Card>

      {/* Security & Identity Card */}
      <Card className="space-y-4">
        <h3 className="font-mono font-bold text-sm text-white flex items-center gap-2">
          <Shield className="w-4 h-4 text-cyan-400" />
          Security &amp; Identity
        </h3>

        {user ? (
          <div className="space-y-4">
            {/* Current user info */}
            <div className="p-4 rounded-xl bg-surface-900 border border-white/10 flex items-center gap-4">
              <div className="w-10 h-10 rounded-full bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-white font-bold font-mono text-lg shrink-0">
                {user.username.charAt(0).toUpperCase()}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono font-bold text-white text-sm">{user.username}</span>
                  <span
                    className={`text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded border uppercase ${roleBadge[user.role] ?? roleBadge.viewer}`}
                  >
                    {user.role}
                  </span>
                  {user.is_active ? (
                    <span className="text-[10px] font-mono text-emerald-400 flex items-center gap-1">
                      <CheckCircle2 className="w-3 h-3" /> ACTIVE
                    </span>
                  ) : (
                    <span className="text-[10px] font-mono text-rose-400 flex items-center gap-1">
                      <XCircle className="w-3 h-3" /> INACTIVE
                    </span>
                  )}
                </div>
                <div className="text-xs text-slate-400 font-mono mt-0.5 truncate">{user.email}</div>
                {user.full_name && (
                  <div className="text-xs text-slate-500 font-mono truncate">{user.full_name}</div>
                )}
              </div>
              <div className="text-right shrink-0 hidden sm:block">
                <div className="text-[10px] font-mono text-slate-500">MEMBER SINCE</div>
                <div className="text-xs font-mono text-slate-300">
                  {new Date(user.created_at).toLocaleDateString()}
                </div>
              </div>
            </div>

            {/* Audit log table — admin only */}
            {isAdmin && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-mono font-semibold text-slate-300 flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5 text-slate-400" />
                    Recent Audit Events
                  </h4>
                  <span className="text-[10px] font-mono text-slate-500">Last 10 entries</span>
                </div>

                {auditLoading ? (
                  <div className="text-xs font-mono text-slate-500 py-4 text-center">Loading audit log…</div>
                ) : !auditData?.items?.length ? (
                  <div className="text-xs font-mono text-slate-500 py-4 text-center">No audit events recorded yet.</div>
                ) : (
                  <div className="overflow-x-auto rounded-xl border border-white/[0.07]">
                    <table className="w-full text-xs font-mono">
                      <thead>
                        <tr className="border-b border-white/[0.07] bg-surface-900/60">
                          <th className="px-3 py-2 text-left text-slate-400 font-semibold">Time</th>
                          <th className="px-3 py-2 text-left text-slate-400 font-semibold">User</th>
                          <th className="px-3 py-2 text-left text-slate-400 font-semibold">Action</th>
                          <th className="px-3 py-2 text-left text-slate-400 font-semibold">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {auditData.items.map((log: AuditLog) => {
                          const cfg = auditStatusConfig[log.status] ?? auditStatusConfig.WARNING
                          return (
                            <tr key={log.id} className="border-b border-white/[0.04] hover:bg-white/[0.02] transition-colors">
                              <td className="px-3 py-2 text-slate-500 whitespace-nowrap">
                                {new Date(log.created_at).toLocaleString()}
                              </td>
                              <td className="px-3 py-2 text-slate-300 whitespace-nowrap">
                                {log.username ?? <span className="text-slate-600">system</span>}
                              </td>
                              <td className="px-3 py-2 text-slate-200 whitespace-nowrap">{log.action}</td>
                              <td className="px-3 py-2">
                                <span
                                  className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] font-semibold uppercase ${cfg.cls}`}
                                >
                                  {cfg.icon}
                                  {cfg.label}
                                </span>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="text-xs font-mono text-slate-500 py-4 text-center flex items-center justify-center gap-2">
            <UserIcon className="w-4 h-4" /> Not authenticated
          </div>
        )}
      </Card>
    </div>
  )
}
