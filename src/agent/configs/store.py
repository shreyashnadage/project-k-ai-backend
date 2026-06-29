"""Config store — loads and caches workflow and policy configs.

Supports two sources:
1. Filesystem (config/ directory) — always available, used for dev and bootstrap
2. Database (ai.config_versions table) — primary in production, added in Phase 2

For now (Phase 1), this is filesystem-only. Phase 5 adds DB backend + hot-reload.
"""

from __future__ import annotations

from pathlib import Path

import structlog

from agent.configs.loader import load_policies, load_workflows
from agent.core.exceptions import ConfigError
from agent.core.models import PhasePolicy, WorkflowConfig

log = structlog.get_logger(__name__)


class ConfigStore:
    """Loads and caches all workflow and policy configs."""

    def __init__(self, config_dir: Path | str | None = None) -> None:
        if config_dir is None:
            config_dir = Path("config")
        self._dir = Path(config_dir)
        self._workflows: dict[str, WorkflowConfig] = {}
        self._policies: dict[str, PhasePolicy] = {}
        self._load_filesystem()

    def _load_filesystem(self) -> None:
        self._workflows = load_workflows(self._dir)
        self._policies = load_policies(self._dir)

    def get_workflow(self, workflow_id: str) -> WorkflowConfig:
        wf = self._workflows.get(workflow_id)
        if not wf:
            raise ConfigError(f"Unknown workflow: {workflow_id}")
        return wf

    def get_policy(self, policy_id: str) -> PhasePolicy:
        policy = self._policies.get(policy_id)
        if not policy:
            raise ConfigError(f"Unknown policy: {policy_id}")
        return policy

    def list_workflows(self) -> list[str]:
        return list(self._workflows.keys())

    def reload(self) -> None:
        """Force reload all configs from filesystem."""
        self._load_filesystem()
        log.info("config.reloaded", workflows=len(self._workflows), policies=len(self._policies))
