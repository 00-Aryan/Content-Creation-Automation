"""Module and lane boundary checker for Content Creation Automation.

Enforces architectural boundaries and forbidden imports per lane as defined in:
docs/architecture/pipeline_modularity_and_contract_specification.md
"""

import ast
import os
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple, TypedDict

# Base repository root
REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src" / "content_creation"

# Governance Lane Definitions: folder -> set of forbidden import prefixes


class LaneRule(TypedDict):
    paths: List[str]
    forbidden_prefixes: Set[str]


LANE_RULES: Dict[str, LaneRule] = {
    "Lane 0: Shared Contracts": {
        "paths": ["contracts"],
        "forbidden_prefixes": {
            "content_creation.application",
            "content_creation.generators",
            "content_creation.generation",
            "content_creation.storage",
            "content_creation.ui",
            "content_creation.cli",
            "content_creation.scoring",
            "content_creation.collectors",
            "content_creation.workflow",
            "content_creation.api",
            "fastapi",
        },
    },
    "Lane 1: Ingestion": {
        "paths": ["collectors", "inputs"],
        "forbidden_prefixes": {
            "content_creation.scoring",
            "content_creation.generation",
            "content_creation.ui",
            "content_creation.planning",
        },
    },
    "Lane 2: Scoring": {
        "paths": ["scoring"],
        "forbidden_prefixes": {
            "content_creation.collectors",
            "content_creation.generation",
            "content_creation.ui",
            "content_creation.manifest",
        },
    },
    "Lane 8: Planning": {
        "paths": ["planning"],
        "forbidden_prefixes": {
            "content_creation.collectors",
            "content_creation.ui",
        },
    },
    "Lane 9: API Layer": {
        "paths": ["api"],
        "forbidden_prefixes": {
            "streamlit",
            "content_creation.ui.pages",
            "content_creation.ui.components",
        },
    },
}


def get_imports(file_path: Path) -> List[Tuple[int, str]]:
    """Extract all imported module names and their line numbers from a Python file."""
    imports: List[Tuple[int, str]] = []
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(content, filename=str(file_path))
    except Exception as e:
        print(f"Warning: Failed to parse AST for {file_path}: {e}")
        return imports

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append((node.lineno, node.module))
    return imports


def check_boundaries() -> List[str]:
    """Scan codebase and verify boundary rules. Returns a list of violation messages."""
    violations: List[str] = []

    for lane_name, rule in LANE_RULES.items():
        forbidden = rule["forbidden_prefixes"]
        for rel_dir in rule["paths"]:
            target_dir = SRC_ROOT / rel_dir
            if not target_dir.exists():
                continue

            for py_file in target_dir.rglob("*.py"):
                file_imports = get_imports(py_file)
                for lineno, imported_mod in file_imports:
                    for forbidden_prefix in forbidden:
                        if imported_mod == forbidden_prefix or imported_mod.startswith(
                            forbidden_prefix + "."
                        ):
                            rel_path = py_file.relative_to(REPO_ROOT)
                            violations.append(
                                f"[{lane_name}] Boundary violation in {rel_path}:{lineno} -> "
                                f"forbidden import '{imported_mod}' (violates {forbidden_prefix})"
                            )

    return violations


def main() -> int:
    print("Checking pipeline lane boundaries and architectural constraints...")
    violations = check_boundaries()
    if violations:
        print(f"\nFAILED: {len(violations)} boundary violation(s) found:")
        for v in violations:
            print(f"  - {v}")
        return 1

    print("SUCCESS: All pipeline lane boundaries and import constraints verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
