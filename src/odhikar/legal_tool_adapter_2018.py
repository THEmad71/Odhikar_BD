"""
Odhikar BD - Experimental 2018 Legal RAG Tool Adapter.

Uses local candidate Gazette evidence only.

No PostgreSQL, Gemini, external APIs, or
production legal decisions.
"""

import math
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from src.odhikar.legal_evidence_guard_2018 import (
    LegalEvidenceGuard2018,
)

from src.odhikar.legal_penalty_mapping_2018 import (
    OFFENCE_SPECS,
    penalty_candidate_2018,
)


class LegalToolAdapter2018:
    """
    Offline adapter for experimental RAG tools.

    Candidate penalty comparisons are not
    verified fines or legal conclusions.
    """

    def __init__(self):
        self.guard = LegalEvidenceGuard2018()

    def lookup_traffic_offence(
        self,
        offence: str,
        vehicle_type: str,
    ) -> dict:

        if (
            not isinstance(offence, str)
            or not offence.strip()
            or not isinstance(vehicle_type, str)
            or not vehicle_type.strip()
        ):
            return {
                "status": "invalid_input",
                "message": (
                    "Offence and vehicle type are required."
                ),
                "production_approved": False,
            }

        result = self.guard.retrieve(
            offence.strip(),
            top_k=5,
        )

        return {
            "status": result["status"],
            "offence_query": offence.strip(),
            "vehicle_type_query": vehicle_type.strip(),
            "message": result["message"],
            "candidate_evidence": result["results"],
            "vehicle_applicability_verified": False,
            "fine_amount_verified": False,
            "legal_conclusion_generated": False,
            "production_approved": False,
        }

    def check_fine_claim(
        self,
        offence_id: str,
        claimed_amount: float,
        receipt_given: bool,
        case_number_given: bool,
    ) -> dict:

        valid_amount = (
            type(claimed_amount) in (int, float)
            and math.isfinite(claimed_amount)
            and claimed_amount >= 0
        )

        if (
            not isinstance(offence_id, str)
            or not offence_id.strip()
            or not valid_amount
            or type(receipt_given) is not bool
            or type(case_number_given) is not bool
        ):
            return {
                "status": "invalid_input",
                "message": "Invalid claim-check input.",
                "production_approved": False,
            }

        offence_key = offence_id.strip()

        missing_items = []

        if not receipt_given:
            missing_items.append("receipt")

        if not case_number_given:
            missing_items.append("case number")

        result = {
            "status": "not_verified",
            "offence_id": offence_key,
            "claimed_amount": claimed_amount,
            "max_fine_bdt": None,
            "candidate_max_fine_bdt": None,
            "candidate_comparison": None,
            "missing_items": missing_items,
            "message": (
                "No independently verified Gazette "
                "penalty mapping is available "
                "for this offence ID."
            ),
            "candidate_evidence": [],
            "fine_amount_verified": False,
            "current_law_verified": False,
            "claim_legality_verified": False,
            "legal_conclusion_generated": False,
            "production_approved": False,
        }

        # Unknown offence IDs must never receive
        # a guessed penalty or cross-reference.
        if offence_key not in OFFENCE_SPECS:
            return result

        try:
            mapping = penalty_candidate_2018(
                offence_key
            )
        except (ValueError, OSError, UnicodeError):
            result["message"] = (
                "The candidate Gazette evidence could "
                "not be validated or loaded."
            )
            return result

        candidate_max = mapping[
            "candidate_max_fine_bdt"
        ]

        comparison = (
            "above_candidate_max"
            if claimed_amount > candidate_max
            else "at_or_below_candidate_max"
        )

        result.update({
            "candidate_max_fine_bdt": candidate_max,
            "candidate_comparison": comparison,
            "candidate_evidence": [
                {
                    "role": "underlying_rule",
                    "citation": mapping["rule_citation"],
                    "text": mapping["rule_evidence"],
                },
                {
                    "role": "punishment_provision",
                    "citation": mapping["penalty_citation"],
                    "text": mapping["penalty_evidence"],
                },
            ],
            "message": (
                "The claimed amount was compared "
                "against a penalty figure extracted "
                "from the unapproved 2018 candidate "
                "corpus. This does NOT establish "
                "the currently applicable fine, "
                "vehicle applicability, or legality "
                "of the claim."
            ),
        })

        return result


# ==========================================
# EXPERIMENTAL PYDANTIC RESPONSE SCHEMAS
# ==========================================

class RAGFineLookupResult(BaseModel):
    """
    Candidate passage retrieval response.
    Never a verified legal ruling.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "candidate_evidence_only",
        "needs_offence_details",
        "outside_2018_scope",
        "no_retrieval_match",
        "invalid_input",
    ]

    message: str

    offence_query: str | None = None
    vehicle_type_query: str | None = None

    candidate_evidence: list[dict[str, Any]] = Field(
        default_factory=list
    )

    vehicle_applicability_verified: Literal[False] = False
    fine_amount_verified: Literal[False] = False
    legal_conclusion_generated: Literal[False] = False
    production_approved: Literal[False] = False


class RAGClaimCheckResult(BaseModel):
    """
    Candidate fine comparison response.

    A candidate comparison must never be
    represented as legal verification.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "not_verified",
        "invalid_input",
    ]

    message: str

    offence_id: str | None = None
    claimed_amount: int | float | None = None

    max_fine_bdt: None = None

    candidate_max_fine_bdt: int | None = None

    candidate_comparison: Literal[
        "above_candidate_max",
        "at_or_below_candidate_max",
    ] | None = None

    missing_items: list[str] = Field(
        default_factory=list
    )

    candidate_evidence: list[dict[str, Any]] = Field(
        default_factory=list
    )

    fine_amount_verified: Literal[False] = False
    current_law_verified: Literal[False] = False
    claim_legality_verified: Literal[False] = False
    legal_conclusion_generated: Literal[False] = False
    production_approved: Literal[False] = False

    @model_validator(mode="after")
    def check_candidate_consistency(self):

        if self.status == "invalid_input":
            if (
                self.candidate_max_fine_bdt is not None
                or self.candidate_comparison is not None
                or self.candidate_evidence
            ):
                raise ValueError(
                    "Invalid input must not include "
                    "candidate penalty evidence."
                )
            return self

        if self.candidate_max_fine_bdt is None:
            if (
                self.candidate_comparison is not None
                or self.candidate_evidence
            ):
                raise ValueError(
                    "Candidate comparison requires "
                    "a candidate maximum."
                )

        else:
            if (
                self.candidate_max_fine_bdt <= 0
                or self.claimed_amount is None
                or self.candidate_comparison is None
                or len(self.candidate_evidence) != 2
            ):
                raise ValueError(
                    "Candidate evidence is incomplete."
                )

            expected = (
                "above_candidate_max"
                if self.claimed_amount
                > self.candidate_max_fine_bdt
                else "at_or_below_candidate_max"
            )

            if self.candidate_comparison != expected:
                raise ValueError(
                    "Candidate comparison is inconsistent."
                )

        return self


def validate_rag_lookup(result: dict) -> dict:
    return RAGFineLookupResult.model_validate(
        result
    ).model_dump()


def validate_rag_claim(result: dict) -> dict:
    return RAGClaimCheckResult.model_validate(
        result
    ).model_dump()
