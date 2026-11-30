"""
Odhikar BD - Experimental LangChain RAG Tools (2018)

Offline testing only.

IMPORTANT:
- Not registered in production ODHIKAR_TOOLS.
- Uses the unapproved 2018 Gazette candidate.
- Does not access PostgreSQL or Gemini.
- Does not establish current legal validity.
"""

from functools import lru_cache

from langchain_core.tools import tool

from src.odhikar.legal_tool_adapter_2018 import (
    LegalToolAdapter2018,
    validate_rag_lookup,
    validate_rag_claim,
)


@lru_cache(maxsize=1)
def get_rag_adapter() -> LegalToolAdapter2018:
    """
    Load the offline candidate corpus once per process.
    """
    return LegalToolAdapter2018()


@tool("rag_lookup_traffic_offence_2018")
def rag_lookup_traffic_offence_2018(
    offence: str,
    vehicle_type: str,
) -> dict:
    """
    Retrieve candidate passages from the Road Transport
    Act 2018 for a specified traffic offence.

    Args:
        offence: Traffic offence description in Bangla,
            English or supported Banglish expressions.
        vehicle_type: Vehicle category supplied by user.

    Returns candidate evidence only, never a verified
    current-law conclusion.
    """

    result = get_rag_adapter().lookup_traffic_offence(
        offence=offence,
        vehicle_type=vehicle_type,
    )

    return validate_rag_lookup(result)


@tool("rag_check_fine_claim_2018")
def rag_check_fine_claim_2018(
    offence_id: str,
    claimed_amount: float,
    receipt_given: bool,
    case_number_given: bool,
) -> dict:
    """
    Compare a claimed amount against an available
    experimental 2018 candidate penalty mapping.

    Args:
        offence_id: Experimental mapped offence identifier.
        claimed_amount: Claimed amount in BDT.
        receipt_given: Whether a receipt was provided.
        case_number_given: Whether a case number was provided.

    Does not certify the legality of any fine.
    """

    result = get_rag_adapter().check_fine_claim(
        offence_id=offence_id,
        claimed_amount=claimed_amount,
        receipt_given=receipt_given,
        case_number_given=case_number_given,
    )

    return validate_rag_claim(result)


EXPERIMENTAL_RAG_TOOLS_2018 = [
    rag_lookup_traffic_offence_2018,
    rag_check_fine_claim_2018,
]
