#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Per-provider catalog filter — what shows up in `provider.list_models()`.

A model gets through when:
  - it is NOT matched by any `exclude` glob, AND
  - either it matches an `include_extra` glob, OR its `tier`
    (`"free"`, defaulted from the catalog tag, or `"paid"`) is enabled.

Defaults are conservative: free is on, paid is off, no extras, no
deny-list — which matches freellama's pre-filter behaviour (only
free-tier models served by default).
"""

import fnmatch
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderFilter:
    include_free: bool = True
    include_paid: bool = False
    include_extra: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    def allows(self, model: dict) -> bool:
        model_id = model.get("id") or ""
        if not model_id:
            return False
        for pattern in self.exclude:
            if fnmatch.fnmatchcase(model_id, pattern):
                return False
        for pattern in self.include_extra:
            if fnmatch.fnmatchcase(model_id, pattern):
                return True
        tier = model.get("tier")
        if not isinstance(tier, str) or not tier:
            tier = "free"
        if tier == "free":
            return self.include_free
        if tier == "paid":
            return self.include_paid
        return False


def build_provider_filter(section: dict) -> ProviderFilter:
    """Construct a ProviderFilter from a [provider.X] toml section."""
    return ProviderFilter(
        include_free=bool(section.get("include_free", True)),
        include_paid=bool(section.get("include_paid", False)),
        include_extra=tuple(
            str(p) for p in (section.get("include_extra") or [])
            if isinstance(p, str) and p
        ),
        exclude=tuple(
            str(p) for p in (section.get("exclude") or [])
            if isinstance(p, str) and p
        ),
    )
