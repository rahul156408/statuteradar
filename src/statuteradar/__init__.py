"""StatuteRadar - neuro-symbolic cross-jurisdictional regulatory conflict detection.

Retrieval + a small local LLM extract structured predicates from statutes.
A deterministic rule engine decides whether two obligations can coexist.
The LLM never decides a conflict.
"""

from statuteradar.schemas import DISCLAIMER, SCHEMA_VERSION

__all__ = ["DISCLAIMER", "SCHEMA_VERSION", "__version__"]

__version__ = "0.1.0"
