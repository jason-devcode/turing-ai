"""BrainContext: redes de células contextuales deterministas.

Ver README.md y docs/ (PRDs y ADRs).
"""

from .engine import Conclusion, Engine, EngineConfig, RunResult
from .expr import ExprError, MissingFact, evaluate, render_template
from .llm import LlmCache, OllamaClient
from .spec import CellSpec, Domain, SpecError, load_domain
from .tools import ToolContext, ToolError, ToolRegistry

__all__ = [
    "CellSpec",
    "Conclusion",
    "Domain",
    "Engine",
    "EngineConfig",
    "ExprError",
    "LlmCache",
    "MissingFact",
    "OllamaClient",
    "RunResult",
    "SpecError",
    "ToolContext",
    "ToolError",
    "ToolRegistry",
    "evaluate",
    "load_domain",
    "render_template",
]
