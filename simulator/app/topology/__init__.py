"""Topology: blueprint definition, custom network loader, and resolution."""

from app.topology.blueprint import (
    NAMED_TOPOLOGIES,
    datacenter_spine_leaf_topology,
    default_topology,
    export_topology_dict,
    load_custom_network,
    parse_custom_network,
    sdwan_branch_topology,
)
from app.topology.resolver import DeviceDirectory, TopologyResolver

__all__ = [
    "default_topology",
    "datacenter_spine_leaf_topology",
    "sdwan_branch_topology",
    "NAMED_TOPOLOGIES",
    "parse_custom_network",
    "load_custom_network",
    "export_topology_dict",
    "TopologyResolver",
    "DeviceDirectory",
]
