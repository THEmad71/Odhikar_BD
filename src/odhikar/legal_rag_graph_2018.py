# ============================================================
# ODHIKAR BD - EXPERIMENTAL 2018 LEGAL RAG GRAPH
# ============================================================
# Local candidate evidence only.
# NO Gemini.
# NO Neon PostgreSQL.
# NO production graph imports.
# NO current-law verification.
# ============================================================

from __future__ import annotations

import math
from typing import Any, TypedDict

from langgraph.graph import StateGraph, START, END

from src.odhikar.legal_evidence_guard_2018 import (
    identify_supported_offence_2018,
)

from src.odhikar.legal_rag_langchain_2018 import (
    rag_lookup_traffic_offence_2018,
    rag_check_fine_claim_2018,
)


SUPPORTED_OFFENCES = {
    "registration_certificate_missing",
    "fitness_certificate_missing_or_expired",
    "route_permit_missing",
}


class CandidateGraphState(TypedDict, total=False):
    operation: str
    question: str
    vehicle_type: str
    offence_id: str
    claimed_amount: float
    receipt_given: bool
    case_number_given: bool

    selected_offence: str | None
    decision: str
    result: dict[str, Any]


def candidate_envelope(
    status: str,
    tool_name: str | None = None,
    evidence: Any = None,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "tool_used": tool_name,
        "evidence": evidence,
        "reason": reason,
        "source_type": "local_2018_candidate_jsonl",
        "production_approved": False,
        "current_law_verified": False,
        "maximum_fine_verified": False,
        "legal_conclusion": False,
    }


def route_request(
    state: CandidateGraphState,
) -> dict[str, Any]:

    operation = state.get("operation", "")

    if operation == "lookup":
        question = state.get("question", "")

        if not isinstance(question, str):
            return {
                "decision": "abstain",
                "result": candidate_envelope(
                    "requires_review",
                    reason="Question must be text.",
                ),
            }

        try:
            offence = identify_supported_offence_2018(
                question
            )
        except (TypeError, ValueError):
            offence = None

        if offence not in SUPPORTED_OFFENCES:
            return {
                "selected_offence": None,
                "decision": "abstain",
                "result": candidate_envelope(
                    "requires_review",
                    reason=(
                        "Offence is unsupported, ambiguous, "
                        "or outside the candidate scope."
                    ),
                ),
            }

        return {
            "selected_offence": offence,
            "decision": "lookup",
        }

    if operation == "claim":
        offence = state.get("offence_id", "")
        amount = state.get("claimed_amount")

        valid_amount = (
            isinstance(amount, (int, float))
            and not isinstance(amount, bool)
            and math.isfinite(amount)
            and amount >= 0
        )

        if (
            offence not in SUPPORTED_OFFENCES
            or not valid_amount
            or type(state.get("receipt_given")) is not bool
            or type(state.get("case_number_given")) is not bool
        ):
            return {
                "decision": "abstain",
                "result": candidate_envelope(
                    "requires_review",
                    reason=(
                        "Unsupported offence or invalid "
                        "fine-claim arguments."
                    ),
                ),
            }

        return {
            "selected_offence": offence,
            "decision": "claim",
        }

    return {
        "decision": "abstain",
        "result": candidate_envelope(
            "requires_review",
            reason="Unknown operation.",
        ),
    }


def select_path(state: CandidateGraphState) -> str:
    return state.get("decision", "abstain")


def execute_candidate_lookup(
    state: CandidateGraphState,
) -> dict[str, Any]:

    try:
        tool_result = rag_lookup_traffic_offence_2018.invoke(
            {
                "offence": state["question"],
                "vehicle_type": state.get(
                    "vehicle_type", "unspecified"
                ),
            }
        )

        if not isinstance(tool_result, dict):
            raise ValueError(
                "Unexpected lookup tool response."
            )

        # Fail closed: only actual candidate evidence
        # may receive the candidate_evidence_only status.
        inner_status = tool_result.get("status")

        if inner_status != "candidate_evidence_only":
            return {
                "result": candidate_envelope(
                    "requires_review",
                    tool_name=None,
                    evidence=None,
                    reason=(
                        "Candidate lookup returned no usable "
                        "evidence or an error."
                    ),
                )
            }

        # Never propagate a verified approval from
        # an experimental candidate tool.
        for flag in (
            "production_approved",
            "current_law_verified",
            "maximum_fine_verified",
        ):
            if tool_result.get(flag) is True:
                raise ValueError(
                    "Candidate safety flag violation."
                )

        # Attach explicit candidate rule/penalty evidence.
        # Similarity ranking is not legal authority.
        from src.odhikar.legal_penalty_mapping_2018 import (
            penalty_candidate_2018,
        )

        mapping = penalty_candidate_2018(
            state["selected_offence"]
        )

        if (
            mapping["production_approved"] is not False
            or mapping["current_law_verified"] is not False
            or mapping["maximum_fine_verified"] is not False
        ):
            raise ValueError(
                "Candidate mapping safety violation."
            )

        tool_result = dict(tool_result)
        tool_result["candidate_rule_penalty_mapping"] = mapping

        return {
            "result": candidate_envelope(
                "candidate_evidence_only",
                tool_name="rag_lookup_traffic_offence_2018",
                evidence=tool_result,
            )
        }

    except Exception:
        return {
            "result": candidate_envelope(
                "retrieval_error",
                reason=(
                    "Candidate evidence could not "
                    "be safely retrieved."
                ),
            )
        }


def execute_candidate_claim(
    state: CandidateGraphState,
) -> dict[str, Any]:

    try:
        tool_result = rag_check_fine_claim_2018.invoke(
            {
                "offence_id": state["selected_offence"],
                "claimed_amount": state["claimed_amount"],
                "receipt_given": state["receipt_given"],
                "case_number_given": state[
                    "case_number_given"
                ],
            }
        )

        if not isinstance(tool_result, dict):
            raise ValueError(
                "Unexpected claim tool response."
            )

        for flag in (
            "production_approved",
            "current_law_verified",
            "maximum_fine_verified",
        ):
            if tool_result.get(flag) is True:
                raise ValueError(
                    "Candidate safety flag violation."
                )

        return {
            "result": candidate_envelope(
                "candidate_comparison_only",
                tool_name="rag_check_fine_claim_2018",
                evidence=tool_result,
            )
        }

    except Exception:
        return {
            "result": candidate_envelope(
                "retrieval_error",
                reason=(
                    "Candidate fine comparison "
                    "could not be completed."
                ),
            )
        }


def abstain(
    state: CandidateGraphState,
) -> dict[str, Any]:
    return {
        "result": state.get(
            "result",
            candidate_envelope(
                "requires_review",
                reason="No supported route selected.",
            ),
        )
    }


builder = StateGraph(CandidateGraphState)

builder.add_node("route_request", route_request)
builder.add_node(
    "candidate_lookup",
    execute_candidate_lookup,
)
builder.add_node(
    "candidate_claim",
    execute_candidate_claim,
)
builder.add_node("abstain", abstain)

builder.add_edge(START, "route_request")

builder.add_conditional_edges(
    "route_request",
    select_path,
    {
        "lookup": "candidate_lookup",
        "claim": "candidate_claim",
        "abstain": "abstain",
    },
)

builder.add_edge("candidate_lookup", END)
builder.add_edge("candidate_claim", END)
builder.add_edge("abstain", END)

# Intentionally no production checkpointer.
legal_rag_graph_2018 = builder.compile()


def run_candidate_lookup(
    question: str,
    vehicle_type: str = "unspecified",
) -> dict[str, Any]:

    state = legal_rag_graph_2018.invoke(
        {
            "operation": "lookup",
            "question": question,
            "vehicle_type": vehicle_type,
        }
    )

    return state["result"]


def run_candidate_claim(
    offence_id: str,
    claimed_amount: float,
    receipt_given: bool,
    case_number_given: bool,
) -> dict[str, Any]:

    state = legal_rag_graph_2018.invoke(
        {
            "operation": "claim",
            "offence_id": offence_id,
            "claimed_amount": claimed_amount,
            "receipt_given": receipt_given,
            "case_number_given": case_number_given,
        }
    )

    return state["result"]