"""Phase 5 - deterministic reasoning.

The LLM writes ``Predicate`` objects and stops there. This package decides
applicability and, from two applicable obligations, whether they can coexist.
No model call happens in here: same inputs must give byte-identical findings, or
the whole neuro-symbolic claim is decorative.

    applicability.py   does a law bind this profile, and why
    engine.py          interval algebra over retention, age and consent
"""

from statuteradar.reason.applicability import applicability_for
from statuteradar.reason.engine import analyse

__all__ = ["analyse", "applicability_for"]
