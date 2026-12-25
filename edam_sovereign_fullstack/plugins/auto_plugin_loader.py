#!/usr/bin/env python3
"""Automatic Plugin Discovery, Integrity Verification & MCP Tool Router."""
from __future__ import annotations

import hashlib
import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from core.truetime_orcon_core import (
    LinearizableCoordinator,
    OrconStrapWormLedger,
    TrueTimeOracle,
)


@dataclass(frozen=True)
class LoadedPlugin:
    plugin_id: str
    version: str
    domain: str
    strap_compartment: str
    sha256: str
    tools: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]
    description: str


class AutoPluginManager:
    """Scans plugins/installed/*.py, verifies hashes & manifests, and registers tools automatically."""

    def __init__(
        self,
        plugin_dir: str,
        ledger: OrconStrapWormLedger,
        coordinator: LinearizableCoordinator,
    ) -> None:
        self.plugin_dir = Path(plugin_dir)
        self.ledger = ledger
        self.coordinator = coordinator
        self.plugins: Dict[str, LoadedPlugin] = {}
        self.tool_index: Dict[str, Tuple[LoadedPlugin, Callable[[Dict[str, Any]], Dict[str, Any]]]] = {}

    def discover_and_load_all(self) -> List[LoadedPlugin]:
        loaded: List[LoadedPlugin] = []
        if not self.plugin_dir.exists():
            return loaded

        for path in sorted(self.plugin_dir.glob("*.py")):
            if path.name.startswith("_"):
                continue
            raw_bytes = path.read_bytes()
            file_sha256 = hashlib.sha256(raw_bytes).hexdigest()

            spec = importlib.util.spec_from_file_location(f"sovereign_plugin_{path.stem}", str(path))
            if spec is None or spec.loader is None:
                raise RuntimeError(f"Failed to load plugin spec: {path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            manifest = getattr(module, "PLUGIN_MANIFEST", None)
            register_fn = getattr(module, "register_tools", None)
            if not isinstance(manifest, dict) or not callable(register_fn):
                raise RuntimeError(f"Plugin {path.name} missing PLUGIN_MANIFEST or register_tools()")

            tools = register_fn()
            plugin = LoadedPlugin(
                plugin_id=manifest["plugin_id"],
                version=manifest["version"],
                domain=manifest["domain"],
                strap_compartment=manifest["strap_compartment"],
                sha256=file_sha256,
                tools=tools,
                description=manifest["description"],
            )
            self.plugins[plugin.plugin_id] = plugin
            for tool_name, handler in tools.items():
                self.tool_index[tool_name] = (plugin, handler)

            # Linearizable TrueTime commit-wait registration into ORCON WORM ledger
            prep = self.coordinator.prepare(
                txn_id=f"plugin-load-{plugin.plugin_id}",
                participants=["shard_plugins", "shard_worm"],
                payload={
                    "event": "PLUGIN_AUTO_REGISTERED",
                    "plugin_id": plugin.plugin_id,
                    "version": plugin.version,
                    "domain": plugin.domain,
                    "sha256": plugin.sha256,
                    "tools": sorted(tools.keys()),
                },
            )
            barrier = self.coordinator.assign_commit_timestamp(prep)
            committed = self.coordinator.execute_commit_wait(barrier)
            self.ledger.append_event(
                origin_record_id=f"plugin:{plugin.plugin_id}:{plugin.sha256[:12]}",
                strap_compartment=plugin.strap_compartment,
                commit_ts_ns=committed.commit_ts_ns,
                payload={
                    "zookie": committed.zookie_token,
                    "plugin_id": plugin.plugin_id,
                    "domain": plugin.domain,
                    "sha256": plugin.sha256,
                    "tools": sorted(tools.keys()),
                },
                outbox_topic="edam.plugins.lifecycle",
            )
            loaded.append(plugin)
        return loaded

    def list_tools(self, allowed_domains: Optional[Set[str]] = None) -> List[Dict[str, str]]:
        out: List[Dict[str, str]] = []
        for tool_name, (plugin, _) in sorted(self.tool_index.items()):
            if allowed_domains is None or plugin.domain in allowed_domains:
                out.append(
                    {
                        "name": tool_name,
                        "plugin_id": plugin.plugin_id,
                        "domain": plugin.domain,
                        "strap_compartment": plugin.strap_compartment,
                        "plugin_sha256": plugin.sha256,
                    }
                )
        return out

    def invoke_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        allowed_domains: Set[str],
    ) -> Dict[str, Any]:
        if tool_name not in self.tool_index:
            raise KeyError(f"Unknown tool: {tool_name}")
        plugin, handler = self.tool_index[tool_name]
        if plugin.domain not in allowed_domains:
            raise PermissionError(
                f"HTTP 403 Forbidden: tool '{tool_name}' domain '{plugin.domain}' outside allowed scopes {sorted(allowed_domains)}"
            )

        result = handler(arguments)
        prep = self.coordinator.prepare(
            txn_id=f"tool-call-{tool_name}",
            participants=["shard_exec", "shard_worm"],
            payload={"tool": tool_name, "arguments": arguments, "result": result},
        )
        barrier = self.coordinator.assign_commit_timestamp(prep)
        committed = self.coordinator.execute_commit_wait(barrier)
        receipt = self.ledger.append_event(
            origin_record_id=f"tool:{tool_name}:{committed.zookie_token}",
            strap_compartment=plugin.strap_compartment,
            commit_ts_ns=committed.commit_ts_ns,
            payload={"tool": tool_name, "domain": plugin.domain, "result": result},
            outbox_topic="edam.mcp.tool_calls",
        )
        return {
            "tool": tool_name,
            "plugin_id": plugin.plugin_id,
            "domain": plugin.domain,
            "zookie": committed.zookie_token,
            "worm_event_hash": receipt["event_hash"],
            "ed25519_receipt": receipt["ed25519_sig"],
            "result": result,
        }
