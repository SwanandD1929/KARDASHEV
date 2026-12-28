"""Abstract interface for AI civilization controllers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models.civilization import AgentDecision, Civilization
from app.models.world import WorldState


class AgentProvider(ABC):
    """Contract implemented by all AI backends (rule-based, LLM APIs, RL policies).

    Implementations MUST return a structured AgentDecision proposal. They never
    mutate WorldState or Civilization directly.
    """

    provider_name: str

    @abstractmethod
    def decide(self, world: WorldState, civilization: Civilization) -> AgentDecision:
        """Propose the next action for a civilization given the current world state."""
