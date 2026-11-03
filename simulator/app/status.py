"""Browsable status endpoint for the simulator.

The simulator is a fire-and-forget job (it has no API of its own), which makes
it hard to see what it is doing once it runs inside Docker.  While a run is
active this module serves a tiny HTTP endpoint from a daemon thread:

    GET  /        -> human readable HTML dashboard (auto-refreshes every 5s)
    GET  /status  -> JSON snapshot of the live counters
    GET  /network -> JSON snapshot of the active network topology
    GET  /health  -> JSON liveness probe (used by the Docker healthcheck)
    POST /scenario -> switch fault-injection scenario
    POST /network  -> apply custom network topology or preset

Deliberately stdlib-only (``http.server``) so the simulator's dependency list
stays minimal and the unit tests never need a web framework.
"""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from app import __version__
from app.config import Settings
from app.core.errors import TopologyError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Live run state published by app.runner and read by the request handlers.
_STATE: dict[str, Any] = {
    "settings": None,
    "scenario": None,
    "network": "default",
    "started_at": None,
    "simulator": None,
}

_SERVER: ThreadingHTTPServer | None = None
_THREAD: threading.Thread | None = None

# Registered by app.runner so POST /scenario can hot-swap the live scenario.
_SCENARIO_HOLDER: dict[str, Any] | None = None

# Registered by app.runner so network topology can be inspected and hot-swapped.
_NETWORK_HOLDER: dict[str, Any] | None = None

# Coarse classification used to colour the fault-injection buttons.
_SCENARIO_KINDS = {
    "normal": "healthy",
    "mixed": "mixed",
    "high_traffic": "stress",
    "spikes": "stress",
    "packet_drops": "fault",
    "errors": "fault",
    "interface_failure": "fault",
    "device_failure": "critical",
}


def set_scenario_holder(holder: dict[str, Any]) -> None:
    """Register the runner's mutable scenario holder (enables hot-swapping)."""
    global _SCENARIO_HOLDER
    _SCENARIO_HOLDER = holder


def set_network_holder(holder: dict[str, Any]) -> None:
    """Register the runner's mutable network holder (enables inspection & hot-swapping)."""
    global _NETWORK_HOLDER
    _NETWORK_HOLDER = holder
    if holder and "source" in holder:
        _STATE["network"] = str(holder["source"])


def list_scenarios() -> list[dict[str, Any]]:
    """Scenario catalog for the dashboard (lazy import keeps startup light)."""
    from app.scenarios.catalog import SCENARIO_FACTORIES  # noqa: PLC0415

    current = _STATE.get("scenario")
    return [
        {
            "name": name,
            "description": factory().description,
            "kind": _SCENARIO_KINDS.get(name, "fault"),
            "active": name == current,
        }
        for name, factory in SCENARIO_FACTORIES.items()
    ]


def get_network_info() -> dict[str, Any]:
    """Inspect the active network topology."""
    from app.topology.blueprint import export_topology_dict  # noqa: PLC0415

    simulator = _STATE.get("simulator")
    blueprint = _NETWORK_HOLDER.get("blueprint") if _NETWORK_HOLDER else None
    devices_data = export_topology_dict(blueprint) if blueprint else []
    interfaces_count = len(getattr(simulator, "interfaces", [])) if simulator else sum(len(d.get("interfaces", [])) for d in devices_data)

    return {
        "network": _STATE.get("network") or "default",
        "devices_count": len(devices_data),
        "interfaces_count": interfaces_count,
        "devices": devices_data,
    }


def switch_scenario(name: str) -> dict[str, Any]:
    """Swap the live scenario (called by the dashboard's fault buttons)."""
    from app.scenarios.catalog import SCENARIO_FACTORIES  # noqa: PLC0415

    if name not in SCENARIO_FACTORIES:
        raise KeyError(name)
    if _SCENARIO_HOLDER is None:
        raise RuntimeError("no active run")

    scenario = SCENARIO_FACTORIES[name]()
    scenario.reset()
    _SCENARIO_HOLDER["scenario"] = scenario
    _STATE["scenario"] = scenario.name

    simulator = _STATE.get("simulator")
    reset_conditions = getattr(simulator, "reset_conditions", None)
    if callable(reset_conditions):
        reset_conditions()
    logger.info("scenario.switched", extra={"stage": "status", "scenario": name})
    return {"name": scenario.name, "description": scenario.description}


def switch_network(network_source: Any) -> dict[str, Any]:
    """Swap the active simulated network topology dynamically."""
    from app.topology import export_topology_dict, load_custom_network  # noqa: PLC0415
    from app.topology.resolver import TopologyResolver  # noqa: PLC0415

    if _NETWORK_HOLDER is None:
        raise RuntimeError("no active run — simulator is not running")

    blueprint = load_custom_network(network_source)
    resolver = _NETWORK_HOLDER.get("resolver") or TopologyResolver(None, allow_synthetic=True)

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # In thread pool or nested loop
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                new_interfaces = pool.submit(asyncio.run, resolver.resolve(blueprint)).result()
        else:
            new_interfaces = loop.run_until_complete(resolver.resolve(blueprint))
    except Exception:
        new_interfaces = asyncio.run(resolver.resolve(blueprint))

    _NETWORK_HOLDER["blueprint"] = blueprint
    source_label = network_source if isinstance(network_source, str) else "custom_json"
    _NETWORK_HOLDER["source"] = source_label
    _STATE["network"] = source_label

    simulator = _STATE.get("simulator")
    if simulator is not None and hasattr(simulator, "update_interfaces"):
        simulator.update_interfaces(new_interfaces)

    logger.info(
        "network.switched",
        extra={
            "stage": "status",
            "network": source_label,
            "devices": len(blueprint),
            "interfaces": len(new_interfaces),
        },
    )
    return {
        "ok": True,
        "network": source_label,
        "devices": len(blueprint),
        "interfaces": len(new_interfaces),
        "blueprint": export_topology_dict(blueprint),
    }


def start(settings: Settings, scenario: str) -> None:
    """Start the status server (no-op when disabled or already running)."""
    global _SERVER, _THREAD
    if not settings.status_enabled:
        return
    if _SERVER is not None:
        return

    _STATE.update(
        settings=settings,
        scenario=scenario,
        started_at=datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        simulator=None,
    )
    try:
        server = ThreadingHTTPServer((settings.host, settings.port), _StatusHandler)
    except OSError as exc:
        logger.error(
            "status.start_failed",
            extra={"stage": "status", "port": settings.port, "error": str(exc)},
        )
        return

    _SERVER = server
    _THREAD = threading.Thread(
        target=server.serve_forever,
        name="simulator-status",
        daemon=True,
    )
    _THREAD.start()
    logger.info("status.started", extra={"stage": "status", "port": settings.port})


def set_simulator(simulator: Any) -> None:
    """Publish the live engine instance so endpoints can read its totals."""
    _STATE["simulator"] = simulator


def stop() -> None:
    """Stop the status server if it is running (safe to call repeatedly)."""
    global _SERVER, _THREAD
    server, _SERVER = _SERVER, None
    _THREAD = None
    _STATE["simulator"] = None
    if server is not None:
        server.shutdown()
        server.server_close()
        logger.info("status.stopped", extra={"stage": "status"})


def snapshot() -> dict[str, Any]:
    """Live counters + targets, shared by the HTML and JSON endpoints."""
    settings: Settings | None = _STATE["settings"]
    simulator = _STATE["simulator"]
    totals = dict(getattr(simulator, "totals", None) or {})
    blueprint = _NETWORK_HOLDER.get("blueprint") if _NETWORK_HOLDER else None
    device_count = len(blueprint) if blueprint else 6
    interface_count = len(getattr(simulator, "interfaces", [])) if simulator else 0

    return {
        "service": "netops-simulator",
        "version": __version__,
        "status": "running" if simulator is not None else "starting",
        "scenario": _STATE["scenario"],
        "network": {
            "source": _STATE.get("network") or "default",
            "devices": device_count,
            "interfaces": interface_count,
        },
        "started_at": _STATE["started_at"],
        "totals": {
            "ticks": totals.get("ticks", 0),
            "samples": totals.get("samples", 0),
            "accepted": totals.get("accepted", 0),
            "failures": totals.get("failures", 0),
        },
        "interval_seconds": settings.interval_seconds if settings else None,
        "targets": {
            "backend": settings.api_base_url if settings else None,
            "collector": settings.collector_url if settings else None,
        },
        "links": {
            "self": "/",
            "status": "/status",
            "network": "/network",
            "scenarios": "/scenarios",
            "health": "/health",
        },
    }


def _render_html(data: dict[str, Any]) -> str:
    totals = data["totals"]
    targets = data["targets"]
    net_info = data["network"]
    failures = int(totals.get("failures", 0))
    scenarios = list_scenarios()
    curr_scenario = str(data.get("scenario") or "normal")
    curr_network = str(net_info.get("source", "default"))
    device_count = net_info.get("devices", 0)
    iface_count = net_info.get("interfaces", 0)
    interval = data.get("interval_seconds") or 5
    started_at = str(data.get("started_at") or "unknown")
    version = escape(str(data.get("version") or __version__))
    sim_status = escape(str(data.get("status") or "running"))

    scenario_cards_html = []
    for s in scenarios:
        s_name = escape(s["name"])
        s_desc = escape(s["description"])
        s_kind = escape(s["kind"])
        is_active = s["active"]
        active_cls = " active" if is_active else ""
        badge_cls = f"badge-{s_kind}"

        category_group = "fault"
        if s["name"] in ("normal", "mixed"):
            category_group = "baseline"
        elif s["name"] in ("high_traffic", "spikes"):
            category_group = "stress"
        elif s["name"] == "device_failure":
            category_group = "critical"

        scenario_cards_html.append(
            f'<div class="scenario-card{active_cls}" data-scenario="{s_name}" data-category="{category_group}">'
            f'  <div class="card-top">'
            f'    <div class="card-title-wrap">'
            f'      <b class="scenario-title">{s_name}</b>'
            f'      <span class="badge {badge_cls}">{s_kind}</span>'
            f'    </div>'
            f'    <span class="active-indicator" style="display:{"inline-flex" if is_active else "none"}">● Active</span>'
            f'  </div>'
            f'  <p class="scenario-desc">{s_desc}</p>'
            f'  <button class="btn-action" data-s="{s_name}" onclick="inject(this)">'
            f'    <span class="btn-icon">⚡</span> Activate Scenario'
            f'  </button>'
            f'</div>'
        )
    scenarios_html = "\n".join(scenario_cards_html)

    target_cards_html = []
    for key, value in targets.items():
        val_str = str(value or "not configured")
        target_cards_html.append(
            f'<div class="target-card">'
            f'  <div class="target-header">'
            f'    <span class="target-name">{escape(str(key).upper())}</span>'
            f'    <span class="target-badge">Target Host</span>'
            f'  </div>'
            f'  <div class="target-url" title="{escape(val_str)}">{escape(val_str)}</div>'
            f'</div>'
        )
    targets_html = "\n".join(target_cards_html)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NetOps Simulator — Control Plane</title>
<style>
  :root {{
    --bg-base: #090e17;
    --bg-surface: #0f172a;
    --bg-surface-elevated: #162036;
    --bg-surface-hover: #1e293b;
    --border-subtle: rgba(255, 255, 255, 0.08);
    --border-focus: #0ea5e9;
    --text-main: #e2e8f0;
    --text-muted: #94a3b8;
    --text-dim: #64748b;
    --cyan: #06b6d4;
    --cyan-glow: rgba(6, 182, 212, 0.25);
    --emerald: #10b981;
    --amber: #f59e0b;
    --orange: #f97316;
    --rose: #f43f5e;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --font-sans: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
  }}

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: var(--bg-base);
    color: var(--text-main);
    font-family: var(--font-sans);
    line-height: 1.5;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }}

  /* Top Sticky Navigation Bar */
  header {{
    position: sticky;
    top: 0;
    z-index: 50;
    background: rgba(9, 14, 23, 0.92);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border-subtle);
  }}

  .header-inner {{
    max-width: 1200px;
    margin: 0 auto;
    padding: 12px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}

  .brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    text-decoration: none;
    color: inherit;
  }}

  .brand-logo {{
    width: 32px;
    height: 32px;
    background: linear-gradient(135deg, #0ea5e9, #06b6d4);
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: white;
    font-weight: 800;
    font-size: 16px;
    box-shadow: 0 0 16px var(--cyan-glow);
  }}

  .brand-title {{
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.02em;
    color: #f8fafc;
  }}

  .brand-ver {{
    font-size: 11px;
    font-family: var(--font-mono);
    color: var(--text-dim);
    background: rgba(255, 255, 255, 0.05);
    padding: 2px 6px;
    border-radius: 4px;
    margin-left: 6px;
  }}

  /* Navigation Tabs */
  .nav-tabs {{
    display: flex;
    align-items: center;
    gap: 4px;
    background: rgba(15, 23, 42, 0.8);
    padding: 4px;
    border-radius: 10px;
    border: 1px solid var(--border-subtle);
  }}

  .nav-tab {{
    background: transparent;
    border: none;
    color: var(--text-muted);
    font-family: inherit;
    font-size: 13px;
    font-weight: 500;
    padding: 6px 14px;
    border-radius: 7px;
    cursor: pointer;
    transition: all 0.15s ease;
    display: flex;
    align-items: center;
    gap: 6px;
  }}

  .nav-tab:hover {{
    color: var(--text-main);
    background: rgba(255, 255, 255, 0.04);
  }}

  .nav-tab.active {{
    color: #38bdf8;
    background: var(--bg-surface-elevated);
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
  }}

  /* Header Controls */
  .header-actions {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}

  .status-badge {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    background: rgba(16, 185, 129, 0.12);
    color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.25);
  }}

  .pulse-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #10b981;
    box-shadow: 0 0 8px #10b981;
    animation: blink 1.6s infinite ease-in-out;
  }}

  @keyframes blink {{
    0%, 100% {{ opacity: 1; transform: scale(1); }}
    50% {{ opacity: 0.4; transform: scale(0.85); }}
  }}

  .btn-ctrl {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-muted);
    font-family: inherit;
    font-size: 12px;
    padding: 6px 12px;
    border-radius: 8px;
    cursor: pointer;
    transition: all 0.15s ease;
    display: flex;
    align-items: center;
    gap: 6px;
  }}

  .btn-ctrl:hover {{
    color: var(--text-main);
    border-color: rgba(255, 255, 255, 0.18);
  }}

  .btn-ctrl.active {{
    color: #38bdf8;
    border-color: rgba(56, 189, 248, 0.4);
    background: rgba(56, 189, 248, 0.08);
  }}

  /* Sub-header Live Status Strip */
  .status-strip {{
    background: rgba(15, 23, 42, 0.6);
    border-bottom: 1px solid var(--border-subtle);
    font-size: 12px;
    padding: 8px 24px;
  }}

  .status-strip-inner {{
    max-width: 1200px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    color: var(--text-muted);
  }}

  .status-items {{
    display: flex;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
  }}

  .strip-item strong {{
    color: #f1f5f9;
    font-family: var(--font-mono);
  }}

  .strip-pill {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: rgba(255, 255, 255, 0.05);
    padding: 2px 8px;
    border-radius: 6px;
    font-family: var(--font-mono);
    color: #38bdf8;
    font-size: 11px;
  }}

  /* Main Container */
  main {{
    max-width: 1200px;
    margin: 0 auto;
    padding: 24px;
    flex: 1;
    width: 100%;
  }}

  /* Tab Content Panels */
  .tab-pane {{
    display: none;
    animation: fadeIn 0.15s ease;
  }}

  .tab-pane.active {{
    display: block;
  }}

  @keyframes fadeIn {{
    from {{ opacity: 0; transform: translateY(4px); }}
    to {{ opacity: 1; transform: translateY(0); }}
  }}

  /* KPI Metrics Grid */
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 16px;
    margin-bottom: 24px;
  }}

  .kpi-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px;
    position: relative;
    overflow: hidden;
    transition: transform 0.15s ease, border-color 0.15s ease;
  }}

  .kpi-card:hover {{
    transform: translateY(-2px);
    border-color: rgba(255, 255, 255, 0.15);
  }}

  .kpi-label {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-dim);
    font-weight: 600;
    margin-bottom: 8px;
  }}

  .kpi-val {{
    font-family: var(--font-mono);
    font-size: 28px;
    font-weight: 700;
    color: #38bdf8;
    line-height: 1.1;
  }}

  .kpi-val.bad {{
    color: var(--rose);
  }}

  .kpi-val.good {{
    color: var(--emerald);
  }}

  .kpi-sub {{
    font-size: 11px;
    color: var(--text-muted);
    margin-top: 6px;
  }}

  /* Quick Actions Bar */
  .quick-bar {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px;
    margin-bottom: 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
  }}

  .quick-title {{
    font-size: 13px;
    font-weight: 600;
    color: #e2e8f0;
    display: flex;
    align-items: center;
    gap: 6px;
  }}

  .quick-chips {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}

  .chip-btn {{
    background: var(--bg-surface-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-main);
    font-family: inherit;
    font-size: 12px;
    padding: 5px 12px;
    border-radius: 6px;
    cursor: pointer;
    transition: all 0.15s ease;
  }}

  .chip-btn:hover {{
    border-color: #38bdf8;
    color: #38bdf8;
  }}

  /* Section Titles */
  .section-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 14px;
  }}

  .section-title {{
    font-size: 14px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-muted);
    display: flex;
    align-items: center;
    gap: 8px;
  }}

  .section-desc {{
    font-size: 13px;
    color: var(--text-dim);
    margin-bottom: 16px;
  }}

  /* Filter Bar for Scenarios */
  .filter-bar {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 16px;
    flex-wrap: wrap;
  }}

  .filter-pill {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    color: var(--text-muted);
    font-size: 12px;
    padding: 4px 12px;
    border-radius: 999px;
    cursor: pointer;
    transition: all 0.15s ease;
  }}

  .filter-pill:hover {{
    color: var(--text-main);
  }}

  .filter-pill.active {{
    background: rgba(56, 189, 248, 0.12);
    border-color: rgba(56, 189, 248, 0.4);
    color: #38bdf8;
    font-weight: 600;
  }}

  /* Scenario Cards Grid */
  .scenarios-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 16px;
  }}

  .scenario-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    transition: all 0.15s ease;
    position: relative;
  }}

  .scenario-card:hover {{
    border-color: rgba(56, 189, 248, 0.4);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
  }}

  .scenario-card.active {{
    border-color: #38bdf8;
    background: linear-gradient(180deg, rgba(56, 189, 248, 0.05) 0%, var(--bg-surface) 100%);
    box-shadow: 0 0 16px rgba(56, 189, 248, 0.12);
  }}

  .card-top {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
  }}

  .card-title-wrap {{
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}

  .scenario-title {{
    font-family: var(--font-mono);
    font-size: 14px;
    color: #f8fafc;
  }}

  .badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    width: fit-content;
  }}

  .badge-healthy {{ background: rgba(16, 185, 129, 0.15); color: #34d399; }}
  .badge-mixed {{ background: rgba(6, 182, 212, 0.15); color: #22d3ee; }}
  .badge-stress {{ background: rgba(245, 158, 11, 0.15); color: #fbbf24; }}
  .badge-fault {{ background: rgba(249, 115, 22, 0.15); color: #fb923c; }}
  .badge-critical {{ background: rgba(244, 63, 94, 0.15); color: #f87171; }}

  .active-indicator {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 10px;
    font-weight: 700;
    color: #38bdf8;
    background: rgba(56, 189, 248, 0.15);
    padding: 2px 6px;
    border-radius: 4px;
  }}

  .scenario-desc {{
    font-size: 12px;
    color: var(--text-muted);
    line-height: 1.4;
    margin-bottom: 16px;
    flex: 1;
  }}

  .btn-action {{
    background: var(--bg-surface-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-main);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    padding: 8px 14px;
    border-radius: 8px;
    cursor: pointer;
    transition: all 0.15s ease;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    width: 100%;
  }}

  .btn-action:hover {{
    background: rgba(56, 189, 248, 0.12);
    border-color: #38bdf8;
    color: #38bdf8;
  }}

  .scenario-card.active .btn-action {{
    background: rgba(56, 189, 248, 0.2);
    border-color: #38bdf8;
    color: #38bdf8;
  }}

  /* Presets & Topology Grid */
  .presets-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: 16px;
    margin-bottom: 24px;
  }}

  .preset-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    transition: all 0.15s ease;
  }}

  .preset-card:hover {{
    border-color: rgba(56, 189, 248, 0.4);
  }}

  .preset-title {{
    font-size: 14px;
    font-weight: 700;
    color: #f8fafc;
    margin-bottom: 4px;
  }}

  .preset-desc {{
    font-size: 12px;
    color: var(--text-muted);
    line-height: 1.4;
    margin-bottom: 14px;
  }}

  /* Custom JSON Editor Box */
  .editor-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 18px;
    margin-bottom: 24px;
  }}

  .editor-controls {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 12px;
  }}

  .editor-select {{
    background: var(--bg-surface-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-main);
    font-family: inherit;
    font-size: 12px;
    padding: 6px 12px;
    border-radius: 6px;
    cursor: pointer;
  }}

  .editor-actions {{
    display: flex;
    align-items: center;
    gap: 8px;
  }}

  textarea.code-editor {{
    width: 100%;
    min-height: 180px;
    background: #090e17;
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    color: #38bdf8;
    font-family: var(--font-mono);
    font-size: 12px;
    line-height: 1.5;
    padding: 12px;
    resize: vertical;
    tab-size: 2;
  }}

  textarea.code-editor:focus {{
    outline: none;
    border-color: #38bdf8;
    box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.15);
  }}

  /* Device Explorer */
  .device-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: 14px;
  }}

  .device-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 10px;
    padding: 14px;
  }}

  .device-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
    padding-bottom: 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  }}

  .device-name {{
    font-family: var(--font-mono);
    font-weight: 700;
    font-size: 13px;
    color: #f8fafc;
  }}

  .device-ip {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--text-dim);
    display: block;
  }}

  .iface-list {{
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}

  .iface-pill {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: rgba(255, 255, 255, 0.03);
    padding: 4px 8px;
    border-radius: 6px;
    font-size: 11px;
    font-family: var(--font-mono);
  }}

  .iface-name {{
    color: #38bdf8;
    font-weight: 600;
  }}

  .iface-meta {{
    color: var(--text-dim);
  }}

  /* Target Host Cards */
  .targets-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 16px;
    margin-bottom: 24px;
  }}

  .target-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px;
  }}

  .target-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }}

  .target-name {{
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: var(--text-dim);
  }}

  .target-badge {{
    font-size: 10px;
    background: rgba(255, 255, 255, 0.05);
    padding: 2px 6px;
    border-radius: 4px;
    color: var(--text-muted);
  }}

  .target-url {{
    font-family: var(--font-mono);
    font-size: 13px;
    color: #38bdf8;
    word-break: break-all;
  }}

  /* API Routes Table */
  .endpoints-table {{
    width: 100%;
    border-collapse: collapse;
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    overflow: hidden;
  }}

  .endpoints-table th, .endpoints-table td {{
    padding: 12px 16px;
    text-align: left;
    border-bottom: 1px solid var(--border-subtle);
    font-size: 13px;
  }}

  .endpoints-table th {{
    background: rgba(15, 23, 42, 0.9);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-dim);
  }}

  .method-badge {{
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
  }}

  .method-get {{ background: rgba(16, 185, 129, 0.15); color: #34d399; }}
  .method-post {{ background: rgba(6, 182, 212, 0.15); color: #22d3ee; }}

  .endpoint-path {{
    font-family: var(--font-mono);
    font-weight: 600;
    color: #f8fafc;
  }}

  /* Floating Toast Notification */
  .toast {{
    position: fixed;
    bottom: 24px;
    right: 24px;
    z-index: 100;
    background: #1e293b;
    border: 1px solid var(--border-subtle);
    border-radius: 10px;
    padding: 12px 18px;
    font-size: 13px;
    color: #f8fafc;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.5);
    display: flex;
    align-items: center;
    gap: 8px;
    transform: translateY(100px);
    opacity: 0;
    transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    pointer-events: none;
  }}

  .toast.show {{
    transform: translateY(0);
    opacity: 1;
    pointer-events: auto;
  }}

  .toast.ok {{ border-left: 4px solid var(--emerald); }}
  .toast.err {{ border-left: 4px solid var(--rose); }}
  .toast.busy {{ border-left: 4px solid var(--amber); }}

  /* Result banners */
  .result {{
    margin-top: 10px;
    font-size: 12px;
    min-height: 18px;
    font-family: var(--font-mono);
  }}
  .result.ok {{ color: var(--emerald); }}
  .result.err {{ color: var(--rose); }}
  .result.busy {{ color: var(--amber); }}

  /* Response Preview Drawer */
  .preview-box {{
    margin-top: 10px;
    background: #090e17;
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    padding: 12px;
    font-family: var(--font-mono);
    font-size: 11px;
    max-height: 240px;
    overflow-y: auto;
    color: #94a3b8;
    white-space: pre-wrap;
    display: none;
  }}
</style>
</head>
<body>

<!-- Header -->
<header>
  <div class="header-inner">
    <a href="/" class="brand">
      <div class="brand-logo">N</div>
      <div>
        <span class="brand-title">NetOps Simulator</span>
        <span class="brand-ver">v{version}</span>
      </div>
    </a>

    <!-- Top Navigation Tabs -->
    <nav class="nav-tabs" aria-label="Simulator Navigation">
      <button class="nav-tab active" id="nav-btn-overview" onclick="setTab('overview')">
        <span>📊</span> Overview
      </button>
      <button class="nav-tab" id="nav-btn-scenarios" onclick="setTab('scenarios')">
        <span>⚡</span> Fault Injection
      </button>
      <button class="nav-tab" id="nav-btn-topology" onclick="setTab('topology')">
        <span>🌐</span> Network Topology
      </button>
      <button class="nav-tab" id="nav-btn-endpoints" onclick="setTab('endpoints')">
        <span>🔌</span> Endpoints & API
      </button>
    </nav>

    <!-- Header Actions -->
    <div class="header-actions">
      <div class="status-badge">
        <span class="pulse-dot"></span>
        <span id="header-status-text">{sim_status.upper()}</span>
      </div>
      <button class="btn-ctrl active" id="sync-toggle-btn" onclick="toggleLiveSync()" title="Toggle live auto-refresh">
        <span>●</span> Live Sync ON
      </button>
      <button class="btn-ctrl" onclick="manualRefresh()" title="Fetch latest status snapshot">
        <span>↻</span> Refresh
      </button>
    </div>
  </div>
</header>

<!-- Live Status Sub-Strip -->
<div class="status-strip">
  <div class="status-strip-inner">
    <div class="status-items">
      <span class="strip-item">Active Scenario: <strong class="strip-pill" id="stat-scenario-name">{curr_scenario}</strong></span>
      <span class="strip-item">Network Source: <strong class="strip-pill" id="stat-network-name">{curr_network}</strong></span>
      <span class="strip-item">Topology: <strong id="stat-devices-ifaces">{device_count} devices / {iface_count} ifaces</strong></span>
      <span class="strip-item">Interval: <strong>{interval}s</strong></span>
    </div>
    <div>
      <span class="strip-item" style="color:var(--text-dim)">Last synced: <span id="last-sync-time">Just now</span></span>
    </div>
  </div>
</div>

<main>
  <!-- TAB 1: OVERVIEW -->
  <div class="tab-pane active" id="tab-overview">
    <!-- KPI Metric Cards -->
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Ticks Processed</div>
        <div class="kpi-val" id="stat-ticks">{totals.get("ticks", 0):,}</div>
        <div class="kpi-sub">Simulation tick cycle ({interval}s step)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Telemetry Samples</div>
        <div class="kpi-val" id="stat-samples">{totals.get("samples", 0):,}</div>
        <div class="kpi-sub">Total interface samples pushed</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Accepted Ingests</div>
        <div class="kpi-val good" id="stat-accepted">{totals.get("accepted", 0):,}</div>
        <div class="kpi-sub">Successfully acknowledged</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Ingest Failures</div>
        <div class="kpi-val{' bad' if failures > 0 else ' good'}" id="stat-failures">{failures:,}</div>
        <div class="kpi-sub">{"Network / ingestion errors" if failures > 0 else "Zero ingestion drops"}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Active Topology</div>
        <div class="kpi-val" style="font-size:20px" id="kpi-network-source">{curr_network}</div>
        <div class="kpi-sub" id="kpi-dev-count">{device_count} devices &middot; {iface_count} interfaces</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Fault Profile</div>
        <div class="kpi-val" style="font-size:20px" id="kpi-scenario-name">{curr_scenario}</div>
        <div class="kpi-sub">Current anomaly behavior</div>
      </div>
    </div>

    <!-- Quick Shortcuts Bar -->
    <div class="quick-bar">
      <div class="quick-title">
        <span>⚡</span> Quick Fault Scenario Switch
      </div>
      <div class="quick-chips">
        <button class="chip-btn" onclick="quickScenario('normal')">normal (Healthy)</button>
        <button class="chip-btn" onclick="quickScenario('mixed')">mixed (Default)</button>
        <button class="chip-btn" onclick="quickScenario('high_traffic')">high_traffic</button>
        <button class="chip-btn" onclick="quickScenario('spikes')">spikes</button>
        <button class="chip-btn" onclick="quickScenario('packet_drops')">packet_drops</button>
        <button class="chip-btn" onclick="setTab('scenarios')" style="color:#38bdf8;">View All 8 Scenarios →</button>
      </div>
    </div>

    <!-- Targets Section -->
    <div class="section-header">
      <div class="section-title">
        <span>🎯</span> Ingestion Target Services
      </div>
      <button class="chip-btn" onclick="setTab('endpoints')">API Details & Docs →</button>
    </div>
    <div class="targets-grid">
      {targets_html}
    </div>
  </div>

  <!-- TAB 2: FAULT INJECTION -->
  <div class="tab-pane" id="tab-scenarios">
    <div class="section-header">
      <div>
        <div class="section-title"><span>⚡</span> Fault Injection Scenarios</div>
        <p class="section-desc">Switch live anomaly generator — changes apply immediately from the next clock tick.</p>
      </div>
      <button class="chip-btn" onclick="quickScenario('normal')">↺ Reset to Normal</button>
    </div>

    <!-- Category Filters -->
    <div class="filter-bar">
      <span class="filter-pill active" onclick="filterScenarios('all', this)">All Scenarios (8)</span>
      <span class="filter-pill" onclick="filterScenarios('baseline', this)">Baseline & Mixed (2)</span>
      <span class="filter-pill" onclick="filterScenarios('stress', this)">Traffic Stress (2)</span>
      <span class="filter-pill" onclick="filterScenarios('fault', this)">Link Degradation (3)</span>
      <span class="filter-pill" onclick="filterScenarios('critical', this)">Critical Outage (1)</span>
    </div>

    <!-- Scenario Cards Grid -->
    <div class="scenarios-grid">
      {scenarios_html}
    </div>
    <div id="inject-result" class="result"></div>
  </div>

  <!-- TAB 3: NETWORK TOPOLOGY -->
  <div class="tab-pane" id="tab-topology">
    <div class="section-header">
      <div>
        <div class="section-title"><span>🌐</span> Network Topology Presets</div>
        <p class="section-desc">Select an architecture preset or supply your own custom multi-device JSON specification.</p>
      </div>
      <a href="/network" target="_blank" class="chip-btn">Raw /network JSON ↗</a>
    </div>

    <!-- Topology Presets -->
    <div class="presets-grid">
      <div class="preset-card">
        <div>
          <div class="preset-title">Campus Enterprise (default)</div>
          <div class="preset-desc">6 devices: 2 core routers, 2 distribution switches, 1 perimeter firewall, 1 campus access point. Balanced realistic topology.</div>
        </div>
        <button class="btn-action" onclick="applyPreset('default')">Deploy Campus Preset</button>
      </div>
      <div class="preset-card">
        <div>
          <div class="preset-title">Datacenter (Spine-Leaf)</div>
          <div class="preset-desc">5 devices: 2 spine switches, 2 leaf switches, and 1 border firewall with high-capacity 100G and 40G interfaces.</div>
        </div>
        <button class="btn-action" onclick="applyPreset('datacenter')">Deploy Datacenter Preset</button>
      </div>
      <div class="preset-card">
        <div>
          <div class="preset-title">SD-WAN (Branch Office)</div>
          <div class="preset-desc">3 devices: Branch SD-WAN edge gateway, access switch, and wireless AP with dual WAN uplink uplinks.</div>
        </div>
        <button class="btn-action" onclick="applyPreset('sdwan')">Deploy SD-WAN Preset</button>
      </div>
    </div>

    <!-- Custom JSON Topology Editor -->
    <div class="editor-card">
      <div class="editor-controls">
        <div class="quick-title"><span>📝</span> Custom JSON Topology Specification</div>
        <div class="editor-actions">
          <select id="template-select" class="editor-select" onchange="loadTemplate(this.value)">
            <option value="">-- Load a Sample Template --</option>
            <option value="branch">Branch Office (2 devices, 5 interfaces)</option>
            <option value="datacenter">Datacenter Spine-Leaf (2 spines, 2 leaves)</option>
            <option value="minimal">Minimal Edge Router (1 device)</option>
          </select>
          <button class="chip-btn" onclick="formatJson()">Prettify JSON</button>
          <button class="chip-btn" onclick="clearJson()">Clear</button>
          <button class="chip-btn" style="background:#0284c7;color:#fff;" onclick="applyCustomJson()">Apply Custom JSON</button>
        </div>
      </div>
      <textarea id="custom-json" class="code-editor" rows="6" placeholder='[
  {{
    "hostname": "EDGE-1",
    "ip_address": "10.0.1.1",
    "device_type": "router",
    "interfaces": [
      {{"name": "eth0", "capacity_bps": 1000000000, "baseline_utilization": 0.35, "status": "UP"}}
    ]
  }}
]'></textarea>
      <div id="net-result" class="result"></div>
    </div>

    <!-- Live Devices Inspector -->
    <div class="section-header" style="margin-top:24px;">
      <div>
        <div class="section-title"><span>🔍</span> Active Devices & Interfaces Inspector</div>
        <p class="section-desc">Currently simulated devices, management IPs, and live interface configurations.</p>
      </div>
      <button class="chip-btn" onclick="loadDevicesExplorer()">↻ Refresh Explorer</button>
    </div>
    <div id="devices-explorer-content">
      <div class="device-card" style="text-align:center; padding:24px; color:var(--text-dim);">
        Click "Refresh Explorer" to load live device list.
      </div>
    </div>
  </div>

  <!-- TAB 4: ENDPOINTS & API -->
  <div class="tab-pane" id="tab-endpoints">
    <div class="section-header">
      <div>
        <div class="section-title"><span>🔌</span> Simulator API Endpoints</div>
        <p class="section-desc">Direct HTTP routes exposed by the simulator daemon for inspection and orchestration.</p>
      </div>
    </div>

    <table class="endpoints-table">
      <thead>
        <tr>
          <th>Method</th>
          <th>Endpoint</th>
          <th>Description</th>
          <th>Action</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><span class="method-badge method-get">GET</span></td>
          <td class="endpoint-path">/status</td>
          <td>JSON snapshot of live counters, scenario, and targets</td>
          <td><button class="chip-btn" onclick="testEndpoint('/status')">Send GET</button></td>
        </tr>
        <tr>
          <td><span class="method-badge method-get">GET</span></td>
          <td class="endpoint-path">/network</td>
          <td>Full active topology blueprint including all devices & interfaces</td>
          <td><button class="chip-btn" onclick="testEndpoint('/network')">Send GET</button></td>
        </tr>
        <tr>
          <td><span class="method-badge method-get">GET</span></td>
          <td class="endpoint-path">/scenarios</td>
          <td>Catalog of all available fault-injection scenarios</td>
          <td><button class="chip-btn" onclick="testEndpoint('/scenarios')">Send GET</button></td>
        </tr>
        <tr>
          <td><span class="method-badge method-get">GET</span></td>
          <td class="endpoint-path">/health</td>
          <td>Liveness probe used by Docker health checks</td>
          <td><button class="chip-btn" onclick="testEndpoint('/health')">Send GET</button></td>
        </tr>
        <tr>
          <td><span class="method-badge method-post">POST</span></td>
          <td class="endpoint-path">/scenario</td>
          <td>Hot-swap active fault scenario (body: <code>{{"name": "spikes"}}</code>)</td>
          <td><span style="color:var(--text-dim);font-size:12px;">Trigger via UI</span></td>
        </tr>
        <tr>
          <td><span class="method-badge method-post">POST</span></td>
          <td class="endpoint-path">/network</td>
          <td>Hot-swap network topology preset or custom JSON definition</td>
          <td><span style="color:var(--text-dim);font-size:12px;">Trigger via UI</span></td>
        </tr>
      </tbody>
    </table>

    <div id="endpoint-preview" class="preview-box"></div>
  </div>
</main>

<!-- Floating Toast Notification -->
<div id="toast" class="toast">
  <span id="toast-text">Action completed</span>
</div>

<script>
let isPolling = true;
let pollTimer = null;
let toastTimeout = null;

const TEMPLATES = {{
  branch: [
    {{
      "hostname": "BRANCH-ROUTER-01",
      "ip_address": "172.16.1.1",
      "device_type": "router",
      "interfaces": [
        {{"name": "Gi0/0/0", "interface_type": "ethernet", "capacity_bps": 1000000000, "baseline_utilization": 0.40, "status": "UP"}},
        {{"name": "Gi0/0/1", "interface_type": "ethernet", "capacity_bps": 1000000000, "baseline_utilization": 0.25, "status": "UP"}}
      ]
    }},
    {{
      "hostname": "BRANCH-SW-01",
      "ip_address": "172.16.1.2",
      "device_type": "switch",
      "interfaces": [
        {{"name": "Gi1/0/1", "interface_type": "ethernet", "capacity_bps": 1000000000, "baseline_utilization": 0.30, "status": "UP"}},
        {{"name": "Gi1/0/2", "interface_type": "ethernet", "capacity_bps": 1000000000, "baseline_utilization": 0.15, "status": "UP"}},
        {{"name": "Vlan10", "interface_type": "vlan", "capacity_bps": 1000000000, "baseline_utilization": 0.20, "status": "UP"}}
      ]
    }}
  ],
  datacenter: [
    {{
      "hostname": "SPINE-01",
      "ip_address": "10.100.1.1",
      "device_type": "switch",
      "interfaces": [
        {{"name": "HundredGigE0/1", "capacity_bps": 100000000000, "baseline_utilization": 0.65, "status": "UP"}},
        {{"name": "HundredGigE0/2", "capacity_bps": 100000000000, "baseline_utilization": 0.65, "status": "UP"}}
      ]
    }},
    {{
      "hostname": "LEAF-01",
      "ip_address": "10.100.2.1",
      "device_type": "switch",
      "interfaces": [
        {{"name": "HundredGigE0/1", "capacity_bps": 100000000000, "baseline_utilization": 0.55, "status": "UP"}},
        {{"name": "FortyGigE0/1", "capacity_bps": 40000000000, "baseline_utilization": 0.40, "status": "UP"}}
      ]
    }}
  ],
  minimal: [
    {{
      "hostname": "EDGE-R1",
      "ip_address": "10.0.1.1",
      "device_type": "router",
      "interfaces": [
        {{"name": "eth0", "capacity_bps": 1000000000, "baseline_utilization": 0.35, "status": "UP"}}
      ]
    }}
  ]
}};

// Tab Navigation
function setTab(tabId) {{
  document.querySelectorAll('.tab-pane').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.nav-tab').forEach(el => el.classList.remove('active'));
  
  const pane = document.getElementById('tab-' + tabId);
  const btn = document.getElementById('nav-btn-' + tabId);
  if (pane) pane.classList.add('active');
  if (btn) btn.classList.add('active');
  
  try {{
    history.replaceState(null, null, '#' + tabId);
  }} catch(e) {{}}
  
  if (tabId === 'topology') {{
    loadDevicesExplorer();
  }}
}}

// Scenario Filter
function filterScenarios(category, pillEl) {{
  document.querySelectorAll('.filter-pill').forEach(el => el.classList.remove('active'));
  if (pillEl) pillEl.classList.add('active');
  
  document.querySelectorAll('.scenario-card').forEach(card => {{
    if (category === 'all' || card.dataset.category === category) {{
      card.style.display = 'flex';
    }} else {{
      card.style.display = 'none';
    }}
  }});
}}

// Toast Notifications
function showToast(msg, type = 'ok') {{
  const toast = document.getElementById('toast');
  const text = document.getElementById('toast-text');
  text.textContent = msg;
  toast.className = 'toast show ' + type;
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => {{
    toast.className = 'toast';
  }}, 3500);
}}

// Live Polling
async function refreshStatus() {{
  try {{
    const r = await fetch('/status');
    if (!r.ok) return;
    const data = await r.json();
    updateLiveDashboard(data);
  }} catch(e) {{
    console.debug('Status poll error:', e);
  }}
}}

function updateLiveDashboard(data) {{
  const totals = data.totals || {{}};
  const net = data.network || {{}};
  
  const ticksEl = document.getElementById('stat-ticks');
  if (ticksEl) ticksEl.textContent = Number(totals.ticks || 0).toLocaleString();
  
  const samplesEl = document.getElementById('stat-samples');
  if (samplesEl) samplesEl.textContent = Number(totals.samples || 0).toLocaleString();
  
  const acceptedEl = document.getElementById('stat-accepted');
  if (acceptedEl) acceptedEl.textContent = Number(totals.accepted || 0).toLocaleString();
  
  const failuresEl = document.getElementById('stat-failures');
  if (failuresEl) {{
    const failures = Number(totals.failures || 0);
    failuresEl.textContent = failures.toLocaleString();
    if (failures > 0) {{
      failuresEl.className = 'kpi-val bad';
    }} else {{
      failuresEl.className = 'kpi-val good';
    }}
  }}

  const scenarioName = data.scenario || 'normal';
  const scStrip = document.getElementById('stat-scenario-name');
  if (scStrip) scStrip.textContent = scenarioName;
  const scKpi = document.getElementById('kpi-scenario-name');
  if (scKpi) scKpi.textContent = scenarioName;

  const netSource = net.source || 'default';
  const netStrip = document.getElementById('stat-network-name');
  if (netStrip) netStrip.textContent = netSource;
  const netKpi = document.getElementById('kpi-network-source');
  if (netKpi) netKpi.textContent = netSource;

  const devIfacesText = (net.devices || 0) + ' devices / ' + (net.interfaces || 0) + ' ifaces';
  const devIfStrip = document.getElementById('stat-devices-ifaces');
  if (devIfStrip) devIfStrip.textContent = devIfacesText;
  const devIfKpi = document.getElementById('kpi-dev-count');
  if (devIfKpi) devIfKpi.textContent = devIfacesText;

  // Active state on scenario cards
  document.querySelectorAll('.scenario-card').forEach(card => {{
    const s = card.dataset.scenario;
    const indicator = card.querySelector('.active-indicator');
    if (s === scenarioName) {{
      card.classList.add('active');
      if (indicator) indicator.style.display = 'inline-flex';
    }} else {{
      card.classList.remove('active');
      if (indicator) indicator.style.display = 'none';
    }}
  }});

  const syncTime = document.getElementById('last-sync-time');
  if (syncTime) syncTime.textContent = new Date().toLocaleTimeString();
}}

function toggleLiveSync() {{
  isPolling = !isPolling;
  const btn = document.getElementById('sync-toggle-btn');
  if (isPolling) {{
    btn.innerHTML = '<span>●</span> Live Sync ON';
    btn.classList.add('active');
    startAutoPolling();
    showToast('Live background sync resumed', 'ok');
  }} else {{
    btn.innerHTML = '<span>⏸</span> Sync Paused';
    btn.classList.remove('active');
    if (pollTimer) clearInterval(pollTimer);
    showToast('Live sync paused', 'busy');
  }}
}}

function startAutoPolling() {{
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(refreshStatus, 3000);
}}

function manualRefresh() {{
  refreshStatus();
  showToast('Refreshed status snapshot', 'ok');
}}

// Scenario Actions
async function quickScenario(name) {{
  await executeScenarioSwitch(name);
}}

async function inject(btn) {{
  const name = btn.dataset.s;
  await executeScenarioSwitch(name);
}}

async function executeScenarioSwitch(name) {{
  const el = document.getElementById('inject-result');
  if (el) {{
    el.className = 'result busy';
    el.textContent = '→ Switching to ' + name + ' …';
  }}
  try {{
    const r = await fetch('/scenario', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ name: name }})
    }});
    const d = await r.json();
    if (r.ok) {{
      const msg = '✔ Scenario "' + d.scenario + '" active (takes effect next tick)';
      if (el) {{
        el.className = 'result ok';
        el.textContent = msg;
      }}
      showToast(msg, 'ok');
      refreshStatus();
    }} else {{
      const err = '✖ ' + (d.detail || 'Switch failed');
      if (el) {{
        el.className = 'result err';
        el.textContent = err;
      }}
      showToast(err, 'err');
    }}
  }} catch(e) {{
    const err = '✖ Network error: ' + e;
    if (el) {{
      el.className = 'result err';
      el.textContent = err;
    }}
    showToast(err, 'err');
  }}
}}

// Topology Actions
async function applyPreset(name) {{
  const el = document.getElementById('net-result');
  if (el) {{
    el.className = 'result busy';
    el.textContent = '→ Applying topology preset "' + name + '" …';
  }}
  try {{
    const r = await fetch('/network', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ preset: name }})
    }});
    const d = await r.json();
    if (r.ok) {{
      const msg = '✔ Switched to ' + d.network + ' (' + d.devices + ' devices, ' + d.interfaces + ' interfaces)';
      if (el) {{
        el.className = 'result ok';
        el.textContent = msg;
      }}
      showToast(msg, 'ok');
      refreshStatus();
      loadDevicesExplorer();
    }} else {{
      const err = '✖ ' + (d.detail || 'Preset application failed');
      if (el) {{
        el.className = 'result err';
        el.textContent = err;
      }}
      showToast(err, 'err');
    }}
  }} catch(e) {{
    const err = '✖ ' + e;
    if (el) {{
      el.className = 'result err';
      el.textContent = err;
    }}
    showToast(err, 'err');
  }}
}}

async function applyCustomJson() {{
  const el = document.getElementById('net-result');
  const txt = document.getElementById('custom-json').value.trim();
  if (!txt) {{
    if (el) {{
      el.className = 'result err';
      el.textContent = '✖ Please provide JSON topology input in the box above.';
    }}
    showToast('JSON topology input is empty', 'err');
    return;
  }}
  if (el) {{
    el.className = 'result busy';
    el.textContent = '→ Validating and applying custom network …';
  }}
  try {{
    const parsed = JSON.parse(txt);
    const r = await fetch('/network', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify(parsed)
    }});
    const d = await r.json();
    if (r.ok) {{
      const msg = '✔ Custom network deployed (' + d.devices + ' devices, ' + d.interfaces + ' interfaces)';
      if (el) {{
        el.className = 'result ok';
        el.textContent = msg;
      }}
      showToast(msg, 'ok');
      refreshStatus();
      loadDevicesExplorer();
    }} else {{
      const err = '✖ ' + (d.detail || 'Deployment failed');
      if (el) {{
        el.className = 'result err';
        el.textContent = err;
      }}
      showToast(err, 'err');
    }}
  }} catch(e) {{
    const err = '✖ Invalid JSON syntax: ' + e;
    if (el) {{
      el.className = 'result err';
      el.textContent = err;
    }}
    showToast(err, 'err');
  }}
}}

function loadTemplate(key) {{
  if (!key || !TEMPLATES[key]) return;
  const editor = document.getElementById('custom-json');
  editor.value = JSON.stringify(TEMPLATES[key], null, 2);
  showToast('Loaded ' + key + ' template', 'ok');
}}

function formatJson() {{
  const editor = document.getElementById('custom-json');
  try {{
    const parsed = JSON.parse(editor.value);
    editor.value = JSON.stringify(parsed, null, 2);
    showToast('JSON formatted', 'ok');
  }} catch(e) {{
    showToast('Cannot format invalid JSON: ' + e, 'err');
  }}
}}

function clearJson() {{
  document.getElementById('custom-json').value = '';
  document.getElementById('template-select').value = '';
}}

// Live Devices Explorer
async function loadDevicesExplorer() {{
  const container = document.getElementById('devices-explorer-content');
  if (!container) return;
  container.innerHTML = '<div style="color:var(--text-dim);padding:14px;font-family:var(--font-mono);font-size:12px;">Loading active topology from /network …</div>';
  try {{
    const r = await fetch('/network');
    const data = await r.json();
    const devices = data.devices || [];
    if (devices.length === 0) {{
      container.innerHTML = '<div style="color:var(--text-dim);padding:14px;">No devices active in current topology.</div>';
      return;
    }}
    let html = '<div class="device-grid">';
    devices.forEach(dev => {{
      const ifaces = dev.interfaces || [];
      const badgeCls = dev.device_type === 'router' ? 'badge-mixed' : (dev.device_type === 'firewall' ? 'badge-stress' : 'badge-healthy');
      html += '<div class="device-card">' +
        '<div class="device-header">' +
          '<div>' +
            '<span class="device-name">' + (dev.hostname || 'Device') + '</span>' +
            '<span class="device-ip">' + (dev.ip_address || 'dhcp') + '</span>' +
          '</div>' +
          '<span class="badge ' + badgeCls + '">' + (dev.device_type || 'node') + '</span>' +
        '</div>' +
        '<div class="iface-list">';
      ifaces.forEach(iface => {{
        const cap = iface.capacity_bps ? (iface.capacity_bps >= 1000000000 ? (iface.capacity_bps / 1000000000) + ' Gbps' : (iface.capacity_bps / 1000000) + ' Mbps') : '1 Gbps';
        const util = Math.round((iface.baseline_utilization || 0) * 100) + '%';
        html += '<div class="iface-pill">' +
          '<span class="iface-name">' + (iface.name || 'eth0') + '</span>' +
          '<span class="iface-meta">' + cap + ' &middot; ' + util + ' base</span>' +
        '</div>';
      }});
      html += '</div></div>';
    }});
    html += '</div>';
    container.innerHTML = html;
  }} catch(e) {{
    container.innerHTML = '<div class="result err">Failed to load device list: ' + e + '</div>';
  }}
}}

// API Route Tester
async function testEndpoint(path) {{
  const preview = document.getElementById('endpoint-preview');
  preview.style.display = 'block';
  preview.textContent = 'Loading GET ' + path + ' …';
  try {{
    const r = await fetch(path);
    const d = await r.json();
    preview.textContent = '// ' + r.status + ' OK - ' + path + '\\n' + JSON.stringify(d, null, 2);
  }} catch(e) {{
    preview.textContent = '// Error: ' + e;
  }}
}}

// Initializer
window.addEventListener('DOMContentLoaded', () => {{
  const hash = window.location.hash.replace('#', '');
  if (['overview', 'scenarios', 'topology', 'endpoints'].includes(hash)) {{
    setTab(hash);
  }}
  startAutoPolling();
}});
</script>
</body>
</html>
"""


class _StatusHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler for status, scenarios, and custom network control."""

    server_version = f"NetOpsSimulator/{__version__}"

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, PUT, DELETE")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if path == "/":
            self._send(200, "text/html; charset=utf-8", _render_html(snapshot()))
        elif path == "/status":
            self._send_json(200, snapshot())
        elif path == "/network":
            self._send_json(200, get_network_info())
        elif path == "/scenarios":
            self._send_json(200, {"current": _STATE.get("scenario"), "items": list_scenarios()})
        elif path == "/health":
            data = snapshot()
            self._send_json(
                200,
                {
                    "status": "ok",
                    "service": data["service"],
                    "version": data["version"],
                },
            )
        else:
            self._send_json(404, {"detail": "Not Found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0].rstrip("/") or "/"

        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"detail": "invalid JSON body"})
            return

        if path == "/scenario":
            name = body.get("name")
            try:
                result = switch_scenario(str(name))
            except KeyError:
                from app.scenarios.catalog import SCENARIO_FACTORIES  # noqa: PLC0415
                self._send_json(
                    400,
                    {
                        "detail": f"unknown scenario '{name}'",
                        "available": sorted(SCENARIO_FACTORIES),
                    },
                )
                return
            except RuntimeError as exc:
                self._send_json(409, {"detail": str(exc)})
                return

            self._send_json(
                200,
                {"ok": True, "scenario": result["name"], "description": result["description"]},
            )

        elif path == "/network":
            # Can be preset name, direct devices list, or custom network spec
            source = body.get("preset") or body.get("network") or body
            try:
                result = switch_network(source)
                self._send_json(200, result)
            except TopologyError as exc:
                self._send_json(400, {"detail": f"Topology error: {exc}"})
            except Exception as exc:
                self._send_json(500, {"detail": f"Failed to switch network: {exc}"})
        else:
            self._send_json(404, {"detail": "Not Found"})

    def _send_json(self, code: int, payload: dict[str, Any]) -> None:
        self._send(code, "application/json; charset=utf-8", json.dumps(payload))

    def _send(self, code: int, content_type: str, body: str) -> None:
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, PUT, DELETE")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt: str, *args: Any) -> None:
        logger.debug("status.request " + (fmt % args), extra={"stage": "status"})
