"""JSON config file loader — reads workflow and policy configs from filesystem."""

from __future__ import annotations

import json
from pathlib import Path

import structlog

from agent.core.models import PhasePolicy, WorkflowConfig

log = structlog.get_logger(__name__)


def load_workflows(config_dir: Path) -> dict[str, WorkflowConfig]:
    """Load all workflow configs from {config_dir}/workflows/*.json."""
    workflows: dict[str, WorkflowConfig] = {}
    workflows_dir = config_dir / "workflows"
    if not workflows_dir.exists():
        return workflows

    for f in workflows_dir.glob("*.json"):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            wf = WorkflowConfig(**raw)
            workflows[wf.workflow_id] = wf
            log.info("config.workflow_loaded", workflow_id=wf.workflow_id)
        except Exception as e:
            log.error("config.workflow_load_error", file=f.name, error=str(e))

    return workflows


def load_policies(config_dir: Path) -> dict[str, PhasePolicy]:
    """Load all policy configs from {config_dir}/policies/*.json."""
    policies: dict[str, PhasePolicy] = {}
    policies_dir = config_dir / "policies"
    if not policies_dir.exists():
        return policies

    for f in policies_dir.glob("*.json"):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            policy = PhasePolicy(**raw)
            policies[policy.policy_id] = policy
            log.info("config.policy_loaded", policy_id=policy.policy_id)
        except Exception as e:
            log.error("config.policy_load_error", file=f.name, error=str(e))

    return policies
