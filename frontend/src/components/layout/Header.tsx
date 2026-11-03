import React, { useState, useEffect } from 'react'
import { Activity, Bell, Sparkles, LogOut, User as UserIcon } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { healthApi } from '@/services/api'
import { useAlerts } from '@/hooks/useAlerts'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/stores/useAuthStore'

export const Header: React.FC = () => {
  const navigate = useNavigate()
  const { user, logout, isAuthenticated } = useAuthStore()
  const [time, setTime] = useState(new Date().toUTCString().slice(17, 25) + ' UTC')

  useEffect(() => {
    const timer = setInterval(() => {
      setTime(new Date().toUTCString().slice(17, 25) + ' UTC')
    }, 1000)
    return () => clearInterval(timer)
  }, [])

  const { data: health, isLoading: healthLoading } = useQuery({
    queryKey: ['health'],
    queryFn: healthApi.check,
    refetchInterval: 10000,
  })

  const { data: alertsData } = useAlerts({ resolved: false, limit: 1 })
  const activeAlertsCount = alertsData?.total || 0

  const isHealthy = health?.status === 'healthy' && health?.database === 'connected'

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  const roleColors: Record<string, string> = {
    admin: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30',
    operator: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
    viewer: 'bg-slate-500/10 text-slate-400 border-slate-500/30',
  }

  return (
    <header className="h-16 border-b border-white/[0.08] bg-surface-950/80 backdrop-blur-md px-6 flex items-center justify-between z-30 sticky top-0">
      {/* Left: Branding & Status */}
      <div className="flex items-center gap-6">
        <div className="flex items-center gap-3 cursor-pointer" onClick={() => navigate('/')}>
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center shadow-[0_0_15px_rgba(6,182,212,0.4)]">
            <Activity className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold tracking-tight text-white text-base">NetOps</span>
              <span className="text-[10px] font-mono font-medium px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                v{health?.version || '0.1.0'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 font-mono -mt-0.5">
              TELEMETRY & AI COPILOT
            </p>
          </div>
        </div>

        {/* Backend health status badge */}
        <div className="hidden md:flex items-center gap-2 px-2.5 py-1 rounded-full bg-surface-900 border border-white/[0.06] text-xs font-mono">
          <span
            className={`w-2 h-2 rounded-full ${
              healthLoading
                ? 'bg-amber-400 animate-pulse'
                : isHealthy
                ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]'
                : 'bg-rose-500 shadow-[0_0_8px_#f43f5e]'
            }`}
          />
          <span className="text-slate-300">
            {healthLoading ? 'CONNECTING...' : isHealthy ? 'NOC LIVE' : 'BACKEND DOWN'}
          </span>
          <span className="text-slate-600">|</span>
          <span className="text-slate-400">{time}</span>
        </div>
      </div>

      {/* Right: Actions & User Identity */}
      <div className="flex items-center gap-3">
        {/* Alerts quick badge */}
        <button
          onClick={() => navigate('/alerts')}
          className="relative flex items-center gap-2 px-3 py-1.5 rounded-lg bg-surface-900 hover:bg-surface-800 border border-white/[0.08] text-xs font-mono text-slate-300 transition-colors cursor-pointer"
        >
          <Bell className="w-4 h-4 text-amber-400" />
          <span>ALERTS</span>
          {activeAlertsCount > 0 && (
            <span className="px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px] font-bold shadow-[0_0_8px_rgba(244,63,94,0.6)]">
              {activeAlertsCount}
            </span>
          )}
        </button>

        {/* AI Copilot quick toggle */}
        <button
          onClick={() => navigate('/copilot')}
          className="flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-gradient-to-r from-purple-500/20 to-cyan-500/20 hover:from-purple-500/30 hover:to-cyan-500/30 border border-cyan-500/30 text-xs font-medium text-cyan-300 transition-all shadow-[0_0_12px_rgba(6,182,212,0.15)] cursor-pointer"
        >
          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          <span className="font-mono">COPILOT</span>
        </button>

        {/* User Identity & Logout */}
        {isAuthenticated && user ? (
          <div className="flex items-center gap-2 pl-3 border-l border-white/10">
            <div className="flex items-center gap-2 px-2.5 py-1 rounded-xl bg-surface-900 border border-white/[0.08]">
              <div className="w-6 h-6 rounded-lg bg-cyan-500/20 border border-cyan-500/30 flex items-center justify-center text-cyan-300 text-xs font-mono font-bold">
                {user.username.charAt(0).toUpperCase()}
              </div>
              <div className="hidden sm:block text-left">
                <div className="text-xs font-mono font-semibold text-white leading-none">
                  {user.username}
                </div>
                <div className="flex items-center gap-1 mt-1">
                  <span
                    className={`text-[9px] font-mono uppercase px-1.5 py-0.5 rounded border leading-none font-bold ${
                      roleColors[user.role] || roleColors.viewer
                    }`}
                  >
                    {user.role}
                  </span>
                </div>
              </div>
            </div>

            <button
              onClick={handleLogout}
              title="Sign Out"
              className="p-2 rounded-xl bg-surface-900 hover:bg-rose-500/20 border border-white/[0.08] hover:border-rose-500/30 text-slate-400 hover:text-rose-300 transition-all cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        ) : (
          <button
            onClick={() => navigate('/login')}
            className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/30 text-xs font-mono text-cyan-300 transition-all cursor-pointer"
          >
            <UserIcon className="w-3.5 h-3.5" />
            <span>SIGN IN</span>
          </button>
        )}
      </div>
    </header>
  )
}
