/**
 * Simulator API Client
 * Connects to the simulator control plane daemon (:8200) either directly
 * or through the Nginx `/simulator-api/` reverse proxy.
 */

const getSimulatorBaseUrl = (): string => {
  // If running inside standard frontend port (e.g. 3000 or 80 behind nginx)
  if (typeof window !== 'undefined') {
    return '/simulator-api'
  }
  return 'http://127.0.0.1:8200'
}

async function requestSimulator<T>(path: string, options?: RequestInit): Promise<T> {
  const primaryUrl = `${getSimulatorBaseUrl()}${path}`
  try {
    const res = await fetch(primaryUrl, options)
    if (res.ok) {
      return (await res.json()) as T
    }
  } catch {
    // Fallback directly to localhost:8200 for local non-Docker development
    try {
      const fallbackUrl = `http://localhost:8200${path}`
      const fallbackRes = await fetch(fallbackUrl, options)
      if (fallbackRes.ok) {
        return (await fallbackRes.json()) as T
      }
      const err = await fallbackRes.json().catch(() => ({ detail: fallbackRes.statusText }))
      throw new Error(err.detail || 'Simulator request failed')
    } catch (e: any) {
      throw new Error(e.message || 'Unable to communicate with Simulator daemon')
    }
  }
  throw new Error('Simulator request failed')
}

export interface SimulatorStatus {
  service: string
  version: string
  status: string
  scenario: string
  network: {
    source: string
    devices: number
    interfaces: number
  }
  started_at: string
  totals: {
    ticks: number
    samples: number
    accepted: number
    failures: number
  }
  interval_seconds: number
  targets: Record<string, string>
}

export interface ScenarioItem {
  name: string
  description: string
  kind: string
  active: boolean
}

export interface ScenarioCatalog {
  current: string
  items: ScenarioItem[]
}

export interface NetworkInfo {
  network: string
  devices_count: number
  interfaces_count: number
  devices: any[]
}

export const simulatorApi = {
  getStatus: () => requestSimulator<SimulatorStatus>('/status'),
  getScenarios: () => requestSimulator<ScenarioCatalog>('/scenarios'),
  getNetwork: () => requestSimulator<NetworkInfo>('/network'),
  switchScenario: (name: string) =>
    requestSimulator<{ ok: boolean; scenario: string; description: string }>('/scenario', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),
  switchNetwork: (payload: any) =>
    requestSimulator<{ ok: boolean; network: string; devices: number; interfaces: number }>(
      '/network',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    ),
}

