#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agent integration abstract base."""

import abc
from dataclasses import dataclass, field


@dataclass
class LaunchSpec:
    """Result of `prepare_launch`: env to inject + argv to exec."""

    env_updates: dict[str, str] = field(default_factory=dict)
    argv: list[str] = field(default_factory=list)


class BaseIntegration(abc.ABC):
    name: str = "base"
    description: str = ""

    @abc.abstractmethod
    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        """Return env+argv for `freellama run <name>`."""

    def bind(self, base_url: str) -> str:
        """Write persistent config so the agent uses base_url. Return path written."""
        raise NotImplementedError(f"{self.name}: bind not supported")
