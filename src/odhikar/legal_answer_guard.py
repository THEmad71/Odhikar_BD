"""
Conservative, deterministic candidate-RAG output guard.

This is not a current-law section verifier. It prevents
unverified candidate evidence from becoming a confident
LLM-generated legal conclusion.
"""

import json
import re

from langchain_core.messages import ToolMessage

from src.odhikar.active_tools import (
    CANDIDATE_RAG_TOOL_NAMES,
)

ALLOWED_STATUSES = {
    "candidate_evidence_only",
    "not_verified",
    "requires_review",
}

UNVERIFIED_FIELDS = (
    "production_approved",
    "fine_amount_verified",
    "current_law_verified",
    "claim_legality_verified",
    "legal_conclusion_generated",
    "vehicle_applicability_verified",
)


def _collect_chunk_ids(value, found):
    if isinstance(value, dict):
        chunk_id = value.get("chunk_id")

        if (
            isinstance(chunk_id, str)
            and re.fullmatch(r"RTA2018-\d{3}", chunk_id)
        ):
            found.add(chunk_id)

        for child in value.values():
            _collect_chunk_ids(child, found)

    elif isinstance(value, list):
        for child in value:
            _collect_chunk_ids(child, found)


def safe_candidate_response(messages) -> str:
    candidate_messages = [
        message
        for message in messages
        if (
            isinstance(message, ToolMessage)
            and message.name in CANDIDATE_RAG_TOOL_NAMES
        )
    ]

    if not candidate_messages:
        raise ValueError(
            "No candidate RAG tool messages provided."
        )

    statuses = []
    chunk_ids = set()

    for message in candidate_messages:
        try:
            payload = json.loads(message.content)
        except (TypeError, ValueError):
            return (
                "The experimental Gazette tool returned "
                "unreadable evidence. No legal conclusion "
                "can be provided."
            )

        if not isinstance(payload, dict):
            return (
                "The experimental Gazette tool returned "
                "an unexpected response."
            )

        if payload.get("status") not in ALLOWED_STATUSES:
            return (
                "The experimental Gazette evidence "
                "could not be validated. Review required."
            )

        if payload.get("production_approved") is not False:
            return (
                "Candidate source approval is unclear. "
                "No legal conclusion can be provided."
            )

        for field in UNVERIFIED_FIELDS:
            if payload.get(field) is True:
                return (
                    "Conflicting candidate verification "
                    "metadata detected. Review required."
                )

        statuses.append(payload["status"])

        _collect_chunk_ids(
            payload.get("candidate_evidence", []),
            chunk_ids,
        )

    lines = [
        "EXPERIMENTAL GAZETTE EVIDENCE - NOT VERIFIED CURRENT LAW.",
        "",
        "The candidate RAG tool was consulted successfully.",
        "This evidence has not been approved for a definitive",
        "legal section, punishment or fine determination.",
        "",
        "Tool statuses: " + ", ".join(statuses),
    ]

    if chunk_ids:
        lines.append(
            "Candidate chunk IDs: "
            + ", ".join(sorted(chunk_ids))
        )
    else:
        lines.append(
            "No validated chunk IDs could be extracted."
        )

    lines.extend([
        "",
        "The requested legal conclusion requires",
        "verified source evidence before confirmation.",
    ])

    return "\n".join(lines)
