"""Provider-independent AI agent architecture for KARDASHEV."""

from app.agents.base import AgentProvider
from app.agents.rule_based import RuleBasedAgentProvider

__all__ = ["AgentProvider", "RuleBasedAgentProvider"]
