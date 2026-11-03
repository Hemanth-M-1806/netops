import React, { useState, useEffect } from 'react'
import {
  Activity,
  Zap,
  Network,
  Server,
  RefreshCw,
  ExternalLink,
  CheckCircle2,
  AlertTriangle,
  Play,
  Sliders,
  Code2,
  ShieldAlert,
  Sparkles,
} from 'lucide-react'
import { Card } from '@/components/common/Card'
import { Button } from '@/components/common/Button'
import {
  simulatorApi,
  SimulatorStatus,
  ScenarioCatalog,
  NetworkInfo,
} from '@/services/api'

const TEMPLATES: Record<string, any> = {
  branch: [
    {
      hostname: 'BRANCH-ROUTER-01',
      ip_address: '172.16.1.1',
      device_type: 'router',
      interfaces: [
        { name: 'Gi0/0/0', interface_type: 'ethernet', capacity_bps: 1000000000, baseline_utilization: 0.4, status: 'UP' },
        { name: 'Gi0/0/1', interface_type: 'ethernet', capacity_bps: 1000000000, baseline_utilization: 0.25, status: 'UP' },
      ],
    },
    {
      hostname: 'BRANCH-SW-01',
      ip_address: '172.16.1.2',
      device_type: 'switch',
      interfaces: [
        { name: 'Gi1/0/1', interface_type: 'ethernet', capacity_bps: 1000000000, baseline_utilization: 0.3, status: 'UP' },
        { name: 'Gi1/0/2', interface_type: 'ethernet', capacity_bps: 1000000000, baseline_utilization: 0.15, status: 'UP' },
        { name: 'Vlan10', interface_type: 'vlan', capacity_bps: 1000000000, baseline_utilization: 0.2, status: 'UP' },
      ],
    },
  ],
  datacenter: [
    {
      hostname: 'SPINE-01',
      ip_address: '10.100.1.1',
      device_type: 'switch',
      interfaces: [
        { name: 'HundredGigE0/1', capacity_bps: 100000000000, baseline_utilization: 0.65, status: 'UP' },
        { name: 'HundredGigE0/2', capacity_bps: 100000000000, baseline_utilization: 0.65, status: 'UP' },
      ],
    },
    {
      hostname: 'LEAF-01',
      ip_address: '10.100.2.1',
      device_type: 'switch',
      interfaces: [
        { name: 'HundredGigE0/1', capacity_bps: 100000000000, baseline_utilization: 0.55, status: 'UP' },
        { name: 'FortyGigE0/1', capacity_bps: 40000000000, baseline_utilization: 0.4, status: 'UP' },
      ],
    },
  ],
  minimal: [
    {
      hostname: 'EDGE-R1',
      ip_address: '10.0.1.1',
      device_type: 'router',
      interfaces: [
        { name: 'eth0', capacity_bps: 1000000000, baseline_utilization: 0.35, status: 'UP' },
      ],
    },
  ],
}

export const SimulatorPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'scenarios' | 'topology' | 'embedded'>('scenarios')
  const [status, setStatus] = useState<SimulatorStatus | null>(null)
  const [scenarios, setScenarios] = useState<ScenarioCatalog | null>(null)
  const [networkInfo, setNetworkInfo] = useState<NetworkInfo | null>(null)
  const [scenarioFilter, setScenarioFilter] = useState<string>('all')
  const [customJson, setCustomJson] = useState<string>('')
  const [isLiveSync, setIsLiveSync] = useState<boolean>(true)
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false)
  const [toastMessage, setToastMessage] = useState<{ text: string; type: 'ok' | 'err' | 'busy' } | null>(null)

  const showToast = (text: string, type: 'ok' | 'err' | 'busy' = 'ok') => {
    setToastMessage({ text, type })
    setTimeout(() => setToastMessage(null), 3500)
  }

  const fetchSimulatorData = async () => {
    try {
      const [sData, scData, nData] = await Promise.allSettled([
        simulatorApi.getStatus(),
        simulatorApi.getScenarios(),
        simulatorApi.getNetwork(),
      ])
      if (sData.status === 'fulfilled') setStatus(sData.value)
      if (scData.status === 'fulfilled') setScenarios(scData.value)
      if (nData.status === 'fulfilled') setNetworkInfo(nData.value)
    } catch {
      // Ignored during connection retry
    }
  }

  useEffect(() => {
    fetchSimulatorData()
    if (!isLiveSync) return

    const timer = setInterval(() => {
      fetchSimulatorData()
    }, 3000)
    return () => clearInterval(timer)
  }, [isLiveSync])

  const handleSwitchScenario = async (name: string) => {
    setIsSubmitting(true)
    showToast(`Switching scenario to "${name}"...`, 'busy')
    try {
      const res = await simulatorApi.switchScenario(name)
      showToast(`✔ Scenario "${res.scenario}" active! Takes effect next tick.`, 'ok')
      fetchSimulatorData()
    } catch (err: any) {
      showToast(`✖ ${err.message || 'Failed to switch scenario'}`, 'err')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleApplyPreset = async (presetName: string) => {
    setIsSubmitting(true)
    showToast(`Deploying topology preset "${presetName}"...`, 'busy')
    try {
      const res = await simulatorApi.switchNetwork({ preset: presetName })
      showToast(`✔ Deployed ${res.network} (${res.devices} devices, ${res.interfaces} interfaces)`, 'ok')
      fetchSimulatorData()
    } catch (err: any) {
      showToast(`✖ ${err.message || 'Failed to deploy preset'}`, 'err')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleApplyCustomJson = async () => {
    if (!customJson.trim()) {
      showToast('✖ Please provide custom JSON topology', 'err')
      return
    }
    setIsSubmitting(true)
    showToast('Validating and deploying custom topology...', 'busy')
    try {
      const parsed = JSON.parse(customJson)
      const res = await simulatorApi.switchNetwork(parsed)
      showToast(`✔ Custom topology deployed (${res.devices} devices, ${res.interfaces} interfaces)`, 'ok')
      fetchSimulatorData()
    } catch (err: any) {
      showToast(`✖ Invalid JSON or network error: ${err.message}`, 'err')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleLoadTemplate = (key: string) => {
    if (!key || !TEMPLATES[key]) return
    setCustomJson(JSON.stringify(TEMPLATES[key], null, 2))
    showToast(`Loaded ${key} template`, 'ok')
  }

  const handleFormatJson = () => {
    try {
      const parsed = JSON.parse(customJson)
      setCustomJson(JSON.stringify(parsed, null, 2))
      showToast('JSON formatted successfully', 'ok')
    } catch (e: any) {
      showToast(`Cannot format invalid JSON: ${e.message}`, 'err')
    }
  }

  const getScenarioGroup = (name: string): string => {
    if (['normal', 'mixed'].includes(name)) return 'baseline'
    if (['high_traffic', 'spikes'].includes(name)) return 'stress'
    if (name === 'device_failure') return 'critical'
    return 'fault'
  }

  const filteredScenarios = scenarios?.items.filter((s) => {
    if (scenarioFilter === 'all') return true
    return getScenarioGroup(s.name) === scenarioFilter
  }) || []

  return (
    <div className="p-8 space-y-8 max-w-7xl mx-auto text-slate-100">
      {/* Toast Notification */}
      {toastMessage && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-5 py-3 rounded-xl border shadow-2xl font-mono text-xs flex items-center gap-2.5 transition-all ${
            toastMessage.type === 'ok'
              ? 'bg-surface-900 border-emerald-500/40 text-emerald-300'
              : toastMessage.type === 'err'
              ? 'bg-surface-900 border-rose-500/40 text-rose-300'
              : 'bg-surface-900 border-amber-500/40 text-amber-300'
          }`}
        >
          {toastMessage.type === 'ok' ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          ) : toastMessage.type === 'err' ? (
            <AlertTriangle className="w-4 h-4 text-rose-400" />
          ) : (
            <RefreshCw className="w-4 h-4 text-amber-400 animate-spin" />
          )}
          <span>{toastMessage.text}</span>
        </div>
      )}

      {/* Top Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center shadow-[0_0_20px_rgba(6,182,212,0.35)]">
              <Sliders className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-bold font-mono tracking-tight text-white flex items-center gap-2">
                Simulator Control Plane
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                  DAEMON :8200
                </span>
              </h1>
              <p className="text-xs text-slate-400 font-mono mt-0.5">
                FAULT INJECTION, SYNTHETIC TELEMETRY &amp; MULTI-DEVICE TOPOLOGY HOT-SWAP
              </p>
            </div>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center gap-2.5">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setIsLiveSync(!isLiveSync)}
            className={`font-mono text-xs gap-2 ${
              isLiveSync ? 'text-cyan-400 border-cyan-500/30' : 'text-slate-400'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                isLiveSync ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-slate-500'
              }`}
            />
            {isLiveSync ? 'LIVE SYNC: ON' : 'SYNC PAUSED'}
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={fetchSimulatorData}
            className="font-mono text-xs gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5 text-slate-400" />
            <span>Refresh</span>
          </Button>

          <a
            href="http://localhost:8200"
            target="_blank"
            rel="noreferrer"
            className="px-3 py-1.5 rounded-lg bg-surface-900 hover:bg-surface-800 border border-white/10 text-xs font-mono text-slate-300 flex items-center gap-1.5 transition-colors"
          >
            <span>Open :8200 UI</span>
            <ExternalLink className="w-3.5 h-3.5 text-slate-400" />
          </a>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
        <Card className="p-4 space-y-1">
          <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
            TICKS PROCESSED
          </div>
          <div className="font-mono text-xl font-bold text-cyan-400">
            {status?.totals.ticks?.toLocaleString() || '—'}
          </div>
          <div className="text-[10px] font-mono text-slate-500">Step: {status?.interval_seconds || 5}s</div>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
            SAMPLES PUSHED
          </div>
          <div className="font-mono text-xl font-bold text-white">
            {status?.totals.samples?.toLocaleString() || '—'}
          </div>
          <div className="text-[10px] font-mono text-slate-500">Telemetry metrics</div>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
            INGEST ACCEPTED
          </div>
          <div className="font-mono text-xl font-bold text-emerald-400">
            {status?.totals.accepted?.toLocaleString() || '—'}
          </div>
          <div className="text-[10px] font-mono text-emerald-400/80">Acknowledged</div>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
            INGEST FAILURES
          </div>
          <div
            className={`font-mono text-xl font-bold ${
              (status?.totals.failures || 0) > 0 ? 'text-rose-400' : 'text-emerald-400'
            }`}
          >
            {status?.totals.failures?.toLocaleString() || 0}
          </div>
          <div className="text-[10px] font-mono text-slate-500">Zero drops</div>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
            ACTIVE TOPOLOGY
          </div>
          <div className="font-mono text-sm font-bold text-white truncate">
            {status?.network.source || 'default'}
          </div>
          <div className="text-[10px] font-mono text-cyan-400">
            {status?.network.devices || 6} devs / {status?.network.interfaces || 12} ifaces
          </div>
        </Card>

        <Card className="p-4 space-y-1">
          <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
            ACTIVE SCENARIO
          </div>
          <div className="font-mono text-sm font-bold text-amber-400 uppercase truncate">
            {status?.scenario || 'mixed'}
          </div>
          <div className="text-[10px] font-mono text-slate-500">Live anomaly profile</div>
        </Card>
      </div>

      {/* Navigation Tabs */}
      <div className="flex items-center gap-2 border-b border-white/[0.08] pb-3">
        <button
          onClick={() => setActiveTab('scenarios')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono font-semibold transition-all cursor-pointer ${
            activeTab === 'scenarios'
              ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/30 shadow-[0_0_15px_rgba(6,182,212,0.2)]'
              : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
          }`}
        >
          <Zap className="w-3.5 h-3.5" />
          <span>FAULT INJECTION SCENARIOS</span>
        </button>

        <button
          onClick={() => setActiveTab('topology')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono font-semibold transition-all cursor-pointer ${
            activeTab === 'topology'
              ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/30 shadow-[0_0_15px_rgba(6,182,212,0.2)]'
              : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
          }`}
        >
          <Network className="w-3.5 h-3.5" />
          <span>TOPOLOGY MANAGER</span>
        </button>

        <button
          onClick={() => setActiveTab('embedded')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono font-semibold transition-all cursor-pointer ${
            activeTab === 'embedded'
              ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/30 shadow-[0_0_15px_rgba(6,182,212,0.2)]'
              : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
          }`}
        >
          <Activity className="w-3.5 h-3.5" />
          <span>STANDALONE DAEMON VIEW (:8200)</span>
        </button>
      </div>

      {/* TAB 1: FAULT INJECTION SCENARIOS */}
      {activeTab === 'scenarios' && (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold font-mono text-white flex items-center gap-2">
                <Zap className="w-4 h-4 text-amber-400" />
                Select Fault Injection Profile
              </h2>
              <p className="text-xs text-slate-400 font-mono mt-0.5">
                Injected faults alter telemetry in real time — updates take effect from the very next cycle.
              </p>
            </div>

            {/* Category Filter Pills */}
            <div className="flex items-center gap-1.5 flex-wrap">
              {[
                { id: 'all', label: 'All (8)' },
                { id: 'baseline', label: 'Baseline & Mixed' },
                { id: 'stress', label: 'Traffic Stress' },
                { id: 'fault', label: 'Link Faults' },
                { id: 'critical', label: 'Critical Outage' },
              ].map((cat) => (
                <button
                  key={cat.id}
                  onClick={() => setScenarioFilter(cat.id)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono transition-colors cursor-pointer ${
                    scenarioFilter === cat.id
                      ? 'bg-cyan-500/15 text-cyan-400 border border-cyan-500/40 font-bold'
                      : 'bg-surface-900 border border-white/[0.06] text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {cat.label}
                </button>
              ))}
            </div>
          </div>

          {/* Scenario Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {filteredScenarios.map((sc) => {
              const isActive = sc.name === status?.scenario
              const group = getScenarioGroup(sc.name)

              const groupBadgeStyle =
                group === 'baseline'
                  ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                  : group === 'stress'
                  ? 'bg-amber-500/15 text-amber-400 border-amber-500/30'
                  : group === 'critical'
                  ? 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                  : 'bg-orange-500/15 text-orange-400 border-orange-500/30'

              return (
                <Card
                  key={sc.name}
                  className={`p-5 flex flex-col justify-between transition-all duration-200 relative ${
                    isActive
                      ? 'border-cyan-500/60 bg-gradient-to-b from-cyan-500/[0.08] to-surface-900 shadow-[0_0_25px_rgba(6,182,212,0.15)] ring-1 ring-cyan-500/30'
                      : 'hover:border-white/20'
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-mono font-bold text-sm text-white flex items-center gap-1.5">
                          <span>{sc.name}</span>
                        </div>
                        <span className={`inline-block text-[9px] font-mono px-2 py-0.5 rounded-full border mt-1 ${groupBadgeStyle}`}>
                          {sc.kind.toUpperCase()}
                        </span>
                      </div>

                      {isActive && (
                        <span className="flex items-center gap-1 text-[10px] font-mono font-bold text-cyan-400 bg-cyan-500/20 px-2 py-0.5 rounded-full border border-cyan-500/40">
                          <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-ping" />
                          ACTIVE
                        </span>
                      )}
                    </div>

                    <p className="text-xs text-slate-400 font-sans leading-relaxed line-clamp-3">
                      {sc.description}
                    </p>
                  </div>

                  <div className="pt-4 mt-4 border-t border-white/[0.06]">
                    <Button
                      variant={isActive ? 'outline' : 'primary'}
                      size="sm"
                      disabled={isSubmitting || isActive}
                      onClick={() => handleSwitchScenario(sc.name)}
                      className={`w-full font-mono text-xs gap-1.5 justify-center ${
                        isActive ? 'text-cyan-400 border-cyan-500/40 cursor-default' : ''
                      }`}
                    >
                      <Play className="w-3 h-3" />
                      <span>{isActive ? 'CURRENT PROFILE' : 'INJECT SCENARIO'}</span>
                    </Button>
                  </div>
                </Card>
              )
            })}
          </div>
        </div>
      )}

      {/* TAB 2: NETWORK TOPOLOGY MANAGER */}
      {activeTab === 'topology' && (
        <div className="space-y-6">
          <div>
            <h2 className="text-base font-bold font-mono text-white flex items-center gap-2">
              <Network className="w-4 h-4 text-cyan-400" />
              Simulated Network Architecture
            </h2>
            <p className="text-xs text-slate-400 font-mono mt-0.5">
              Deploy standard enterprise network presets or construct custom multi-device topologies via JSON.
            </p>
          </div>

          {/* Architecture Presets */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card className="p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="font-mono font-bold text-sm text-white">Campus Enterprise</h3>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                    6 Devices
                  </span>
                </div>
                <p className="text-xs text-slate-400">
                  2 core routers, 2 distribution switches, 1 perimeter firewall, and 1 campus access point with dual uplinks.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                disabled={isSubmitting}
                onClick={() => handleApplyPreset('default')}
                className="w-full font-mono text-xs justify-center"
              >
                DEPLOY CAMPUS PRESET
              </Button>
            </Card>

            <Card className="p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="font-mono font-bold text-sm text-white">Datacenter (Spine-Leaf)</h3>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20">
                    5 Devices
                  </span>
                </div>
                <p className="text-xs text-slate-400">
                  2 spine switches, 2 leaf switches, and 1 border firewall featuring high-speed 100G and 40G interfaces.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                disabled={isSubmitting}
                onClick={() => handleApplyPreset('datacenter')}
                className="w-full font-mono text-xs justify-center"
              >
                DEPLOY DATACENTER PRESET
              </Button>
            </Card>

            <Card className="p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="font-mono font-bold text-sm text-white">SD-WAN Branch Office</h3>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    3 Devices
                  </span>
                </div>
                <p className="text-xs text-slate-400">
                  Branch edge gateway, distribution switch, and branch wireless AP with dual WAN broadband uplinks.
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                disabled={isSubmitting}
                onClick={() => handleApplyPreset('sdwan')}
                className="w-full font-mono text-xs justify-center"
              >
                DEPLOY SD-WAN PRESET
              </Button>
            </Card>
          </div>

          {/* Custom JSON Topology Editor */}
          <Card className="p-6 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <Code2 className="w-4 h-4 text-cyan-400" />
                <h3 className="font-mono font-bold text-sm text-white">Custom JSON Topology Specification</h3>
              </div>

              <div className="flex items-center gap-2 flex-wrap">
                <select
                  onChange={(e) => handleLoadTemplate(e.target.value)}
                  defaultValue=""
                  className="px-3 py-1.5 rounded-lg bg-surface-950 border border-white/10 text-xs font-mono text-slate-300 focus:outline-none focus:border-cyan-500 cursor-pointer"
                >
                  <option value="" disabled>-- Load Template --</option>
                  <option value="branch">Branch Office (2 devices)</option>
                  <option value="datacenter">Datacenter (Spine-Leaf)</option>
                  <option value="minimal">Minimal Edge Router</option>
                </select>

                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleFormatJson}
                  className="font-mono text-xs"
                >
                  Format JSON
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setCustomJson('')}
                  className="font-mono text-xs text-slate-400"
                >
                  Clear
                </Button>

                <Button
                  variant="primary"
                  size="sm"
                  disabled={isSubmitting}
                  onClick={handleApplyCustomJson}
                  className="font-mono text-xs"
                >
                  Deploy Custom JSON
                </Button>
              </div>
            </div>

            <textarea
              value={customJson}
              onChange={(e) => setCustomJson(e.target.value)}
              placeholder="Paste or load custom JSON network specification here..."
              rows={8}
              className="w-full p-4 rounded-xl bg-surface-950 border border-white/10 font-mono text-xs text-cyan-300 focus:outline-none focus:border-cyan-500/60 focus:ring-1 focus:ring-cyan-500/40"
            />
          </Card>

          {/* Live Device Inspector */}
          {networkInfo?.devices && networkInfo.devices.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-mono font-bold text-sm text-white flex items-center gap-2">
                  <Server className="w-4 h-4 text-emerald-400" />
                  Currently Simulated Devices ({networkInfo.devices.length})
                </h3>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {networkInfo.devices.map((dev: any, idx: number) => {
                  const ifaces = dev.interfaces || []
                  return (
                    <Card key={idx} className="p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="font-mono font-bold text-xs text-white">{dev.hostname}</div>
                          <div className="font-mono text-[10px] text-slate-400">{dev.ip_address || 'dhcp'}</div>
                        </div>
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-surface-950 text-cyan-400 border border-white/10">
                          {dev.device_type}
                        </span>
                      </div>

                      <div className="space-y-1.5 pt-2 border-t border-white/[0.06]">
                        <div className="text-[10px] font-mono text-slate-500">Interfaces ({ifaces.length})</div>
                        <div className="space-y-1">
                          {ifaces.map((iface: any, i: number) => (
                            <div
                              key={i}
                              className="flex items-center justify-between px-2 py-1 rounded bg-surface-950 text-[11px] font-mono"
                            >
                              <span className="text-slate-300">{iface.name}</span>
                              <span className="text-slate-500 text-[10px]">
                                {iface.capacity_bps >= 1000000000
                                  ? `${iface.capacity_bps / 1000000000}G`
                                  : `${iface.capacity_bps / 1000000}M`}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    </Card>
                  )
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: STANDALONE EMBEDDED DAEMON VIEW */}
      {activeTab === 'embedded' && (
        <Card className="p-0 overflow-hidden border-white/10 rounded-2xl">
          <div className="p-3 bg-surface-950/80 border-b border-white/10 flex items-center justify-between text-xs font-mono">
            <span className="text-slate-400 flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
              PROXY: /simulator-api/ &rarr; http://simulator:8200
            </span>
            <a
              href="http://localhost:8200"
              target="_blank"
              rel="noreferrer"
              className="text-cyan-400 hover:text-cyan-300 flex items-center gap-1"
            >
              <span>Open in new window</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
          <iframe
            src="/simulator-api/"
            title="Simulator Control Plane"
            className="w-full h-[750px] border-none bg-surface-950"
          />
        </Card>
      )}
    </div>
  )
}

