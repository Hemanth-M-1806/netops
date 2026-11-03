import React, { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { Activity, ShieldCheck, Lock, User as UserIcon, Eye, EyeOff, Sparkles, Terminal } from 'lucide-react'
import { useAuthStore } from '@/stores/useAuthStore'
import { Button } from '@/components/common/Button'

export const LoginPage: React.FC = () => {
  const navigate = useNavigate()
  const location = useLocation()
  const { login, isLoading, error, clearError } = useAuthStore()

  const [usernameOrEmail, setUsernameOrEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  const from = (location.state as any)?.from?.pathname || '/'

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    clearError()
    if (!usernameOrEmail.trim() || !password) return

    try {
      await login({
        username_or_email: usernameOrEmail.trim(),
        password,
      })
      navigate(from, { replace: true })
    } catch {
      // Error handled by store
    }
  }

  const fillCredentials = (user: string, pass: string) => {
    clearError()
    setUsernameOrEmail(user)
    setPassword(pass)
  }

  return (
    <div className="min-h-screen w-screen flex flex-col items-center justify-center bg-surface-950 text-slate-100 relative overflow-hidden px-4">
      {/* Background ambient lighting */}
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[350px] bg-gradient-to-tr from-cyan-500/10 via-blue-600/10 to-purple-600/10 blur-[120px] pointer-events-none rounded-full" />
      <div className="absolute -bottom-20 right-10 w-96 h-96 bg-cyan-500/5 blur-[100px] pointer-events-none rounded-full" />

      {/* Main card */}
      <div className="w-full max-w-md relative z-10">
        <div className="p-8 rounded-2xl bg-surface-900/80 border border-white/10 backdrop-blur-xl shadow-[0_0_50px_rgba(0,0,0,0.5)] space-y-6">
          {/* Logo & title */}
          <div className="text-center space-y-3">
            <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-cyan-500 to-blue-600 mx-auto flex items-center justify-center shadow-[0_0_25px_rgba(6,182,212,0.4)]">
              <Activity className="w-8 h-8 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-bold font-mono tracking-tight text-white flex items-center justify-center gap-2">
                NetOps <span className="text-cyan-400 font-semibold text-lg font-sans">NOC Portal</span>
              </h1>
              <p className="text-xs text-slate-400 font-mono mt-1">
                SECURE AUTHENTICATION & TELEMETRY ACCESS
              </p>
            </div>
          </div>

          {/* Error Message */}
          {error && (
            <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/25 text-rose-300 text-xs flex items-start gap-2.5">
              <ShieldCheck className="w-4 h-4 shrink-0 text-rose-400 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {/* Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-xs font-mono font-medium text-slate-300">
                USERNAME OR EMAIL
              </label>
              <div className="relative">
                <UserIcon className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  required
                  value={usernameOrEmail}
                  onChange={(e) => setUsernameOrEmail(e.target.value)}
                  placeholder="admin or user@netops.local"
                  className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-surface-950/80 border border-white/10 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/40 transition-colors font-mono"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="block text-xs font-mono font-medium text-slate-300">
                PASSWORD
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full pl-10 pr-10 py-2.5 rounded-xl bg-surface-950/80 border border-white/10 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500/50 focus:ring-1 focus:ring-cyan-500/40 transition-colors font-mono"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 transition-colors cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <Button
              type="submit"
              variant="primary"
              size="lg"
              isLoading={isLoading}
              className="w-full mt-2 font-mono"
            >
              SIGN IN TO NETOPS
            </Button>
          </form>

          {/* Quick Demo Credentials for Different Scenarios */}
          <div className="pt-4 border-t border-white/[0.08] space-y-2.5">
            <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
              <span className="flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
                SELECT LOGIN SCENARIO:
              </span>
              <span className="text-slate-500">Argon2id Secured</span>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => fillCredentials('admin', 'Admin@NetOps2026!')}
                className="px-2.5 py-2 rounded-lg bg-surface-950/60 hover:bg-cyan-500/10 border border-white/[0.08] hover:border-cyan-500/30 text-left transition-colors cursor-pointer group"
              >
                <div className="text-[10px] font-mono font-bold text-cyan-400 flex items-center justify-between">
                  <span>ADMIN</span>
                  <span className="text-[9px] text-slate-500 group-hover:text-cyan-400">Full Access</span>
                </div>
                <div className="text-xs text-slate-300 font-mono mt-0.5 truncate">admin</div>
              </button>

              <button
                type="button"
                onClick={() => fillCredentials('operator', 'Operator@NetOps2026!')}
                className="px-2.5 py-2 rounded-lg bg-surface-950/60 hover:bg-blue-500/10 border border-white/[0.08] hover:border-blue-500/30 text-left transition-colors cursor-pointer group"
              >
                <div className="text-[10px] font-mono font-bold text-blue-400 flex items-center justify-between">
                  <span>OPERATOR</span>
                  <span className="text-[9px] text-slate-500 group-hover:text-blue-400">NOC Triage</span>
                </div>
                <div className="text-xs text-slate-300 font-mono mt-0.5 truncate">operator</div>
              </button>

              <button
                type="button"
                onClick={() => fillCredentials('engineer', 'Engineer@NetOps2026!')}
                className="px-2.5 py-2 rounded-lg bg-surface-950/60 hover:bg-emerald-500/10 border border-white/[0.08] hover:border-emerald-500/30 text-left transition-colors cursor-pointer group"
              >
                <div className="text-[10px] font-mono font-bold text-emerald-400 flex items-center justify-between">
                  <span>ENGINEER</span>
                  <span className="text-[9px] text-slate-500 group-hover:text-emerald-400">Copilot / NetOps</span>
                </div>
                <div className="text-xs text-slate-300 font-mono mt-0.5 truncate">engineer</div>
              </button>

              <button
                type="button"
                onClick={() => fillCredentials('viewer', 'Viewer@NetOps2026!')}
                className="px-2.5 py-2 rounded-lg bg-surface-950/60 hover:bg-purple-500/10 border border-white/[0.08] hover:border-purple-500/30 text-left transition-colors cursor-pointer group"
              >
                <div className="text-[10px] font-mono font-bold text-purple-400 flex items-center justify-between">
                  <span>VIEWER</span>
                  <span className="text-[9px] text-slate-500 group-hover:text-purple-400">Auditor Read-Only</span>
                </div>
                <div className="text-xs text-slate-300 font-mono mt-0.5 truncate">viewer</div>
              </button>
            </div>
          </div>
        </div>

        {/* Footer info */}
        <div className="text-center mt-6 text-xs text-slate-500 font-mono flex items-center justify-center gap-2">
          <Terminal className="w-3.5 h-3.5" />
          <span>NETOPS ENTERPRISE TELEMETRY SUITE &copy; 2026</span>
        </div>
      </div>
    </div>
  )
}

