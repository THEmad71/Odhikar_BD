"""
Odhikar BD - Environment-gated active tool registry.

Public production: existing two Neon tools only.
Local development with explicit flag: four tools.

Experimental Gazette evidence is NOT verified current law.
"""

import os

from src.odhikar.config import settings
from src.odhikar.langchain_tools import ODHIKAR_TOOLS


DEVELOPMENT_ENVIRONMENTS = {
    "development",
    "dev",
    "local",
    "testing",
    "test",
}


def four_tools_enabled() -> bool:
    """
    Temporary production RAG testing.

    Both switches must be enabled.
    Candidate RAG is not verified legal authority.
    """
    environment = str(settings.app_env).strip().lower()

    requested = (
        os.getenv("ODHIKAR_ENABLE_FOUR_TOOLS", "").strip()
        == "1"
    )

    if not requested:
        return False

    if environment in DEVELOPMENT_ENVIRONMENTS:
        return True

    if environment == "production":
        return (
            os.getenv(
                "ODHIKAR_PRODUCTION_RAG_TEST", ""
            ).strip() == "1"
        )

    return False


def build_active_tools():
    tools = list(ODHIKAR_TOOLS)

    if four_tools_enabled():
        from src.odhikar.legal_rag_langchain_2018 import (
            EXPERIMENTAL_RAG_TOOLS_2018,
        )

        tools.extend(EXPERIMENTAL_RAG_TOOLS_2018)

    names = [tool.name for tool in tools]

    if len(names) != len(set(names)):
        raise RuntimeError(
            "Duplicate tool names are not allowed."
        )

    expected = 4 if four_tools_enabled() else 2

    if len(tools) != expected:
        raise RuntimeError(
            f"Expected {expected} tools, got {len(tools)}."
        )

    return tools


ACTIVE_ODHIKAR_TOOLS = build_active_tools()

CANDIDATE_RAG_TOOL_NAMES = frozenset({
    "rag_lookup_traffic_offence_2018",
    "rag_check_fine_claim_2018",
})
