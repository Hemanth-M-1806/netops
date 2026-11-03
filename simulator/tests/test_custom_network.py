"""Tests for custom network topology loading, validation, and execution."""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from app.core.errors import TopologyError
from app.runner import RunConfig, run
from app.status import get_network_info, set_network_holder, set_simulator, switch_network
from app.topology import (
    NAMED_TOPOLOGIES,
    TopologyResolver,
    default_topology,
    export_topology_dict,
    load_custom_network,
    parse_custom_network,
)


def test_parse_custom_network_list():
    raw = [
        {
            "hostname": "EDGE-R1",
            "ip_address": "192.168.1.1",
            "device_type": "router",
            "interfaces": [
                {"name": "Gi0/0", "capacity_bps": 1000000000, "baseline_utilization": 0.3},
                {"name": "Gi0/1", "capacity_bps": 1000000000, "baseline_utilization": 0.2},
            ],
        },
        {
            "hostname": "EDGE-SW1",
            "ip_address": "192.168.1.2",
            "device_type": "switch",
            "interfaces": [
                {"name": "Gi1/0/1", "capacity_bps": 1000000000, "baseline_utilization": 0.4},
            ],
        },
    ]

    devices = parse_custom_network(raw)
    assert len(devices) == 2
    assert devices[0].hostname == "EDGE-R1"
    assert len(devices[0].interfaces) == 2
    assert devices[1].hostname == "EDGE-SW1"
    assert devices[1].device_type == "switch"


def test_parse_custom_network_dict_wrapper():
    raw = {
        "network": "my-custom-net",
        "devices": [
            {
                "hostname": "CORE-1",
                "interfaces": [{"name": "eth0"}],
            }
        ],
    }
    devices = parse_custom_network(raw)
    assert len(devices) == 1
    assert devices[0].hostname == "CORE-1"
    assert devices[0].device_type == "other"
    assert devices[0].interfaces[0].capacity_bps == 1_000_000_000


def test_parse_custom_network_json_string():
    raw_json = json.dumps([{"hostname": "FW-1", "interfaces": [{"name": "eth0"}]}])
    devices = parse_custom_network(raw_json)
    assert len(devices) == 1
    assert devices[0].hostname == "FW-1"


def test_parse_custom_network_presets():
    dc_devices = parse_custom_network("datacenter")
    assert len(dc_devices) == 5
    assert dc_devices[0].hostname == "DC-SPINE-01"

    sdwan_devices = parse_custom_network("sdwan")
    assert len(sdwan_devices) == 3
    assert sdwan_devices[0].hostname == "BRANCH-GW-01"


def test_parse_custom_network_errors():
    # Empty
    with pytest.raises(TopologyError):
        parse_custom_network([])

    # Invalid JSON
    with pytest.raises(TopologyError):
        parse_custom_network("invalid { json")

    # Missing hostname
    with pytest.raises(TopologyError):
        parse_custom_network([{"interfaces": [{"name": "eth0"}]}])

    # Duplicate device hostname
    with pytest.raises(TopologyError):
        parse_custom_network([
            {"hostname": "DUP", "interfaces": [{"name": "eth0"}]},
            {"hostname": "DUP", "interfaces": [{"name": "eth1"}]},
        ])

    # Duplicate interface name
    with pytest.raises(TopologyError):
        parse_custom_network([
            {
                "hostname": "R1",
                "interfaces": [{"name": "eth0"}, {"name": "eth0"}],
            }
        ])


def test_load_custom_network_from_file():
    example_path = Path(__file__).parent.parent / "examples" / "custom_datacenter_network.json"
    devices = load_custom_network(example_path)
    assert len(devices) == 4
    assert devices[0].hostname == "DC-SPINE-01"

    # None / empty defaults
    assert len(load_custom_network(None)) == len(default_topology())


@pytest.mark.asyncio
async def test_topology_resolver_with_custom_network():
    custom_blueprint = [
        {
            "hostname": "CUSTOM-RTR",
            "ip_address": "10.50.0.1",
            "device_type": "router",
            "interfaces": [
                {"name": "Gi0/0", "capacity_bps": 10_000_000_000, "baseline_utilization": 0.5},
            ],
        }
    ]
    devices = parse_custom_network(custom_blueprint)
    resolver = TopologyResolver(directory=None, allow_synthetic=True)
    interfaces = await resolver.resolve(devices)

    assert len(interfaces) == 1
    assert interfaces[0].device_hostname == "CUSTOM-RTR"
    assert interfaces[0].name == "Gi0/0"
    assert interfaces[0].capacity_bps == 10_000_000_000
    assert interfaces[0].baseline_utilization == 0.5


@pytest.mark.asyncio
async def test_runner_with_custom_network():
    custom_net = [
        {
            "hostname": "TEST-R1",
            "interfaces": [
                {"name": "eth0", "capacity_bps": 1_000_000_000, "baseline_utilization": 0.25}
            ],
        }
    ]
    config = RunConfig(
        scenario_name="normal",
        ticks=2,
        dry_run=True,
        custom_network=json.dumps(custom_net),
    )
    summary = await run(config)
    assert summary["interfaces"] == 1
    assert summary["devices"] == 1
    assert summary["totals"]["ticks"] == 2
