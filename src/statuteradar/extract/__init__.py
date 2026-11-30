"""Phase 3 - predicate extraction.

Analogy: the LLM is a junior reader. It hands you a summary card (a Predicate).
Before you file it, you check one thing: does the evidence quote actually appear
in the statute text? If not, you send it back once. If it still fails, you file
the failure and count it - you never silently trust the model.

    grounding.py  the one check that matters: quote in chunk text
    prompt.py     the prompt and its version (bump = re-extract everything)
    llm.py       Ollama HTTP client + on-disk cache
    extractor.py  one chunk -> Predicate | None, with one retry
"""

from __future__ import annotations

PROMPT_VERSION = "v1.1"
MODEL_DEFAULT = "qwen2.5:3b"
