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


# ODHIKAR_DEVELOPMENT_RAG_PRIORITY_V1
# Priority hints for Gemini; production tools remain unchanged.
if (
    "rag_lookup_traffic_offence_2018"
    in {t.name for t in ACTIVE_ODHIKAR_TOOLS}
):
    _priority_descriptions = {
        "rag_lookup_traffic_offence_2018": (
            "PRIMARY TOOL for questions about traffic offences, "
            "violations, legal sections, penalties, and the "
            "Road Transport Act 2018. Use this tool FIRST "
            "for offence information, including Bangla, "
            "Banglish and English questions. Retrieve Gazette "
            "candidate evidence before considering Neon lookup. "
            "This corpus is NOT independently verified; "
            "never present candidate penalties as confirmed law."
        ),
        "rag_check_fine_claim_2018": (
            "PRIMARY TOOL for questions checking whether a "
            "claimed traffic fine is supported by the "
            "Road Transport Act 2018 candidate evidence. "
            "Use this tool FIRST for fine-claim questions "
            "when the offence ID and claim details are known. "
            "Never declare the claim legally valid or invalid "
            "solely from unverified candidate evidence."
        ),
        "lookup_traffic_offence": (
            "SECONDARY FALLBACK TOOL in development mode. "
            "Use Neon offence lookup if the Gazette RAG lookup "
            "does not supply usable evidence, or the user "
            "specifically requests Neon database information."
        ),
        "check_fine_claim": (
            "SECONDARY FALLBACK TOOL in development mode. "
            "Use Neon fine-claim checking when the user "
            "specifically requests the Neon record or "
            "candidate Gazette evidence is insufficient."
        ),
    }

    for _tool in ACTIVE_ODHIKAR_TOOLS:
        _hint = _priority_descriptions.get(_tool.name)
        if _hint:
            _tool.description = _hint
