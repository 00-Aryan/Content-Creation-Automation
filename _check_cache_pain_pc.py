"""Read-only cache check: find entries containing 'pain_pc' and test against strategist validator."""

import json
import sys
from pathlib import Path

cache_dir = Path("data/cache/inference")
if not cache_dir.exists():
    print("Cache directory does not exist — nothing to check.")
    sys.exit(0)

# Cache files have outer format {"text": "<llm reply>", "provider": ..., "model": ...}
# Search for pain_pc in the inner LLM reply text.
hits = []
for f in cache_dir.glob("*.json"):
    try:
        outer = json.loads(f.read_text(errors="ignore"))
        inner = outer.get("text", "")
        if "pain_pc" in inner:
            hits.append((f, inner))
    except Exception:
        pass

if not hits:
    print("No cache files containing 'pain_pc' in LLM reply found.")
    sys.exit(0)

from content_creation.ui.services.client import _education_role_validator

v = _education_role_validator("strategist")
assert v is not None

for path, inner_text in hits:
    result = "REJECTED" if not v(inner_text) else "ACCEPTED"
    try:
        keys = list(json.loads(inner_text.strip()).keys())[:6]
    except Exception:
        keys = ["(unparseable)"]
    print(f"{path.name}: {result}  inner_keys={keys}")
