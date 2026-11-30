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


    # ODHIKAR_CANDIDATE_TEXT_PREVIEW_V2
    # Preserve all original safety checks and warning text.
    import os
    from pathlib import Path

    if (
        os.getenv(
            "ODHIKAR_CANDIDATE_TEXT_PREVIEW", "0"
        ).strip() == "1"
        and chunk_ids
    ):
        corpus_path = (
            Path(__file__).resolve().parent
            / "legal_corpus"
            / "road_transport_act_2018_rag_candidate_v4.jsonl"
        )

        if corpus_path.is_file():
            matched = {}

            with corpus_path.open(
                encoding="utf-8-sig"
            ) as handle:
                for raw_line in handle:
                    if not raw_line.strip():
                        continue

                    try:
                        item = json.loads(raw_line)
                    except (ValueError, TypeError):
                        continue

                    if not isinstance(item, dict):
                        continue

                    chunk_id = item.get("chunk_id")

                    if (
                        chunk_id in chunk_ids
                        and isinstance(item.get("text"), str)
                        and item.get("production_approved") is False
                    ):
                        matched[chunk_id] = item

            lines.extend([
                "",
                "----- CANDIDATE GAZETTE TEXT PREVIEW -----",
                "The passages below are unverified source text.",
                "They are not confirmed current legal advice.",
                "",
            ])

            displayed = 0

            for chunk_id in sorted(chunk_ids):
                item = matched.get(chunk_id)

                if item is None:
                    continue

                passage = item["text"].strip()

                if not passage:
                    continue

                displayed += 1

                lines.extend([
                    "Chunk: " + chunk_id,
                    "Section: " + str(
                        item.get("section", "unknown")
                    ),
                    "PDF page: " + str(
                        item.get("page_start", "unknown")
                    ),
                    passage[:5000],
                    "",
                ])

                if displayed >= 5:
                    break

            if displayed == 0:
                lines.append(
                    "No matching unapproved source text found."
                )

            lines.append(
                "END OF UNVERIFIED CANDIDATE TEXT."
            )
        else:
            lines.extend([
                "",
                "Local candidate corpus unavailable.",
            ])

    return "\n".join(lines)
