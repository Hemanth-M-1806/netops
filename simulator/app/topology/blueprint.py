"""Topology blueprints and custom network loader.

A network blueprint defines the intended devices and interfaces for simulation.
Supports:
- Default built-in campus demo network
- Datacenter spine-leaf fabric
- SD-WAN branch network
- Loading and validating custom network topologies from JSON files, JSON strings, or dicts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.core.errors import TopologyError
from app.core.logging import get_logger
from app.domain.enums import DeviceType, InterfaceStatus, InterfaceType
from app.domain.models import DeviceSpec, InterfaceSpec

logger = get_logger(__name__)

GB = 1_000_000_000
TEN_GB = 10 * GB
FORTY_GB = 40 * GB
HUNDRED_GB = 100 * GB


def _eth(name: str, capacity_bps: int, baseline: float, status: str = InterfaceStatus.UP.value) -> InterfaceSpec:
    return InterfaceSpec(
        name=name,
        interface_type=InterfaceType.ETHERNET.value,
        capacity_bps=capacity_bps,
        baseline_utilization=baseline,
        status=status,
    )


def default_topology() -> list[DeviceSpec]:
    """Return the built-in demo topology."""
    return [
        DeviceSpec(
            hostname="R1",
            ip_address="10.0.0.1",
            device_type=DeviceType.ROUTER.value,
            interfaces=[
                _eth("Gi0/0", TEN_GB, 0.35),
                _eth("Gi0/1", TEN_GB, 0.28),
                _eth("Gi0/2", GB, 0.18),
                InterfaceSpec(
                    name="Lo0",
                    interface_type=InterfaceType.LOOPBACK.value,
                    capacity_bps=GB,
                    baseline_utilization=0.02,
                    status=InterfaceStatus.UP.value,
                ),
            ],
        ),
        DeviceSpec(
            hostname="R2",
            ip_address="10.0.0.2",
            device_type=DeviceType.ROUTER.value,
            interfaces=[
                _eth("Gi0/0", TEN_GB, 0.30),
                _eth("Gi0/1", TEN_GB, 0.22),
                InterfaceSpec(
                    name="Lo0",
                    interface_type=InterfaceType.LOOPBACK.value,
                    capacity_bps=GB,
                    baseline_utilization=0.02,
                ),
            ],
        ),
        DeviceSpec(
            hostname="CORE-SW1",
            ip_address="10.0.0.10",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("Gi1/0/1", TEN_GB, 0.40),
                _eth("Gi1/0/2", TEN_GB, 0.33),
                _eth("Gi1/0/3", GB, 0.15),
                _eth("Gi1/0/4", GB, 0.12),
                InterfaceSpec(
                    name="Vlan10",
                    interface_type=InterfaceType.VLAN.value,
                    capacity_bps=TEN_GB,
                    baseline_utilization=0.45,
                ),
            ],
        ),
        DeviceSpec(
            hostname="CORE-SW2",
            ip_address="10.0.0.11",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("Gi1/0/1", TEN_GB, 0.38),
                _eth("Gi1/0/2", TEN_GB, 0.31),
                InterfaceSpec(
                    name="Vlan10",
                    interface_type=InterfaceType.VLAN.value,
                    capacity_bps=TEN_GB,
                    baseline_utilization=0.42,
                ),
            ],
        ),
        DeviceSpec(
            hostname="FW1",
            ip_address="10.0.0.20",
            device_type=DeviceType.FIREWALL.value,
            interfaces=[
                _eth("eth0", TEN_GB, 0.50),
                _eth("eth1", TEN_GB, 0.47),
            ],
        ),
        DeviceSpec(
            hostname="AP1",
            ip_address="10.0.0.30",
            device_type=DeviceType.ACCESS_POINT.value,
            interfaces=[
                _eth("eth0", GB, 0.20),
                InterfaceSpec(
                    name="wlan0",
                    interface_type=InterfaceType.ETHERNET.value,
                    capacity_bps=GB,
                    baseline_utilization=0.25,
                ),
            ],
        ),
    ]


def datacenter_spine_leaf_topology() -> list[DeviceSpec]:
    """Preset high-capacity datacenter spine-leaf fabric."""
    return [
        DeviceSpec(
            hostname="DC-SPINE-01",
            ip_address="10.200.0.1",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("HundredGig0/1", HUNDRED_GB, 0.45),
                _eth("HundredGig0/2", HUNDRED_GB, 0.40),
                _eth("HundredGig0/3", HUNDRED_GB, 0.38),
                _eth("HundredGig0/4", HUNDRED_GB, 0.35),
            ],
        ),
        DeviceSpec(
            hostname="DC-SPINE-02",
            ip_address="10.200.0.2",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("HundredGig0/1", HUNDRED_GB, 0.42),
                _eth("HundredGig0/2", HUNDRED_GB, 0.39),
                _eth("HundredGig0/3", HUNDRED_GB, 0.36),
                _eth("HundredGig0/4", HUNDRED_GB, 0.33),
            ],
        ),
        DeviceSpec(
            hostname="DC-LEAF-01",
            ip_address="10.200.1.1",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("HundredGig0/1", HUNDRED_GB, 0.45),
                _eth("HundredGig0/2", HUNDRED_GB, 0.42),
                _eth("FortyGig0/1", FORTY_GB, 0.25),
                _eth("FortyGig0/2", FORTY_GB, 0.20),
            ],
        ),
        DeviceSpec(
            hostname="DC-LEAF-02",
            ip_address="10.200.1.2",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("HundredGig0/1", HUNDRED_GB, 0.40),
                _eth("HundredGig0/2", HUNDRED_GB, 0.39),
                _eth("FortyGig0/1", FORTY_GB, 0.22),
                _eth("FortyGig0/2", FORTY_GB, 0.18),
            ],
        ),
        DeviceSpec(
            hostname="DC-FW-BORDER",
            ip_address="10.200.0.254",
            device_type=DeviceType.FIREWALL.value,
            interfaces=[
                _eth("eth0-wan", FORTY_GB, 0.55),
                _eth("eth1-internal", FORTY_GB, 0.50),
            ],
        ),
    ]


def sdwan_branch_topology() -> list[DeviceSpec]:
    """Preset SD-WAN enterprise branch network."""
    return [
        DeviceSpec(
            hostname="BRANCH-GW-01",
            ip_address="192.168.10.1",
            device_type=DeviceType.ROUTER.value,
            interfaces=[
                _eth("GigabitEthernet0/0/0", GB, 0.45),  # MPLS WAN
                _eth("GigabitEthernet0/0/1", GB, 0.30),  # Public Internet
                _eth("GigabitEthernet0/0/2", GB, 0.60),  # LAN Uplink
                InterfaceSpec(
                    name="Tunnel100",
                    interface_type=InterfaceType.TUNNEL.value,
                    capacity_bps=GB,
                    baseline_utilization=0.40,
                ),
            ],
        ),
        DeviceSpec(
            hostname="BRANCH-SW-01",
            ip_address="192.168.10.2",
            device_type=DeviceType.SWITCH.value,
            interfaces=[
                _eth("GigabitEthernet1/0/1", GB, 0.60),
                _eth("GigabitEthernet1/0/2", GB, 0.25),
                _eth("GigabitEthernet1/0/3", GB, 0.15),
                InterfaceSpec(
                    name="Vlan10",
                    interface_type=InterfaceType.VLAN.value,
                    capacity_bps=GB,
                    baseline_utilization=0.35,
                ),
            ],
        ),
        DeviceSpec(
            hostname="BRANCH-AP-01",
            ip_address="192.168.10.50",
            device_type=DeviceType.ACCESS_POINT.value,
            interfaces=[
                _eth("eth0", GB, 0.25),
                InterfaceSpec(
                    name="wlan0",
                    interface_type=InterfaceType.ETHERNET.value,
                    capacity_bps=GB,
                    baseline_utilization=0.30,
                ),
            ],
        ),
    ]


NAMED_TOPOLOGIES = {
    "default": default_topology,
    "campus": default_topology,
    "datacenter": datacenter_spine_leaf_topology,
    "spine_leaf": datacenter_spine_leaf_topology,
    "sdwan": sdwan_branch_topology,
    "branch": sdwan_branch_topology,
}


def parse_custom_network(raw_data: str | list[dict] | dict) -> list[DeviceSpec]:
    """
    Parse and validate a custom network topology specification.

    Accepts:
    - JSON string or dict with a "devices" list
    - JSON string or list of device dicts
    - Named topology string (e.g. 'datacenter', 'branch', 'default')
    """
    data = raw_data
    if isinstance(data, str):
        trimmed = data.strip()
        lower = trimmed.lower()
        if lower in NAMED_TOPOLOGIES:
            return NAMED_TOPOLOGIES[lower]()
        try:
            data = json.loads(trimmed)
        except json.JSONDecodeError as exc:
            raise TopologyError(f"Invalid JSON in custom network specification: {exc}") from exc

    if isinstance(data, dict):
        if "devices" in data:
            data = data["devices"]
        elif "network" in data and isinstance(data["network"], list):
            data = data["network"]
        else:
            raise TopologyError(
                "Custom network dictionary must contain a 'devices' or 'network' list."
            )

    if not isinstance(data, list) or not data:
        raise TopologyError("Custom network specification must be a non-empty list of devices.")

    valid_device_types = {t.value for t in DeviceType}
    valid_interface_types = {t.value for t in InterfaceType}
    valid_interface_statuses = {s.value for s in InterfaceStatus}

    devices: list[DeviceSpec] = []
    seen_hostnames: set[str] = set()

    for idx, d_item in enumerate(data):
        if not isinstance(d_item, dict):
            raise TopologyError(f"Device at index {idx} must be an object/dict.")

        hostname = str(d_item.get("hostname") or "").strip()
        if not hostname:
            raise TopologyError(f"Device at index {idx} missing 'hostname'.")

        if hostname in seen_hostnames:
            raise TopologyError(f"Duplicate device hostname '{hostname}' in custom network.")
        seen_hostnames.add(hostname)

        ip_address = str(d_item.get("ip_address") or f"10.100.{idx // 250}.{(idx % 250) + 1}").strip()

        raw_dev_type = str(d_item.get("device_type", "other")).lower().strip()
        device_type = raw_dev_type if raw_dev_type in valid_device_types else DeviceType.OTHER.value

        raw_interfaces = d_item.get("interfaces", [])
        if not isinstance(raw_interfaces, list) or not raw_interfaces:
            # Provide at least one default ethernet interface if none specified
            raw_interfaces = [{"name": "eth0", "capacity_bps": GB, "baseline_utilization": 0.2}]

        interfaces: list[InterfaceSpec] = []
        seen_iface_names: set[str] = set()

        for if_idx, if_item in enumerate(raw_interfaces):
            if not isinstance(if_item, dict):
                raise TopologyError(
                    f"Interface {if_idx} on device '{hostname}' must be an object."
                )

            if_name = str(if_item.get("name") or "").strip()
            if not if_name:
                raise TopologyError(f"Interface {if_idx} on device '{hostname}' missing 'name'.")

            if if_name in seen_iface_names:
                raise TopologyError(
                    f"Duplicate interface '{if_name}' on device '{hostname}'."
                )
            seen_iface_names.add(if_name)

            raw_if_type = str(if_item.get("interface_type", "ethernet")).lower().strip()
            if_type = raw_if_type if raw_if_type in valid_interface_types else InterfaceType.ETHERNET.value

            try:
                capacity_bps = int(if_item.get("capacity_bps", GB))
                if capacity_bps <= 0:
                    capacity_bps = GB
            except (ValueError, TypeError):
                capacity_bps = GB

            try:
                baseline_util = float(if_item.get("baseline_utilization", 0.20))
                baseline_util = max(0.0, min(1.0, baseline_util))
            except (ValueError, TypeError):
                baseline_util = 0.20

            raw_status = str(if_item.get("status", "UP")).upper().strip()
            status = raw_status if raw_status in valid_interface_statuses else InterfaceStatus.UP.value

            interfaces.append(
                InterfaceSpec(
                    name=if_name,
                    interface_type=if_type,
                    capacity_bps=capacity_bps,
                    baseline_utilization=baseline_util,
                    status=status,
                )
            )

        devices.append(
            DeviceSpec(
                hostname=hostname,
                ip_address=ip_address,
                device_type=device_type,
                interfaces=interfaces,
            )
        )

    logger.info(
        "topology.custom_network_parsed",
        extra={"devices_count": len(devices), "stage": "topology"},
    )
    return devices


def load_custom_network(source: str | Path | dict | list | None) -> list[DeviceSpec]:
    """
    Load a custom network topology from a file path, JSON string, dict/list, or preset name.
    Falls back to `default_topology()` if source is None or empty.
    """
    if not source:
        return default_topology()

    if isinstance(source, (dict, list)):
        return parse_custom_network(source)

    source_str = str(source).strip()
    if not source_str:
        return default_topology()

    # Check if source_str points to an existing file
    p = Path(source_str)
    if p.is_file():
        try:
            content = p.read_text(encoding="utf-8")
            return parse_custom_network(content)
        except OSError as exc:
            raise TopologyError(f"Failed to read custom network file '{source_str}': {exc}") from exc

    # Otherwise parse as raw json or named preset
    return parse_custom_network(source_str)


def export_topology_dict(blueprint: list[DeviceSpec]) -> list[dict[str, Any]]:
    """Convert a DeviceSpec blueprint to JSON-serializable dictionary structure."""
    return [
        {
            "hostname": d.hostname,
            "ip_address": d.ip_address,
            "device_type": d.device_type,
            "interfaces": [
                {
                    "name": i.name,
                    "interface_type": i.interface_type,
                    "capacity_bps": i.capacity_bps,
                    "baseline_utilization": i.baseline_utilization,
                    "status": i.status,
                }
                for i in d.interfaces
            ],
        }
        for d in blueprint
    ]
