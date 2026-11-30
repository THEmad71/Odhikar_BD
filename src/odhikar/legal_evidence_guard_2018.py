"""
Odhikar BD - 2018 Candidate Evidence Guard

Offline-only safety layer.

Does not:
- Generate legal conclusions
- Extract or certify fine amounts
- Determine current law
- Access databases or APIs
"""

from src.odhikar.legal_rag_2018 import (
    LegalRAG2018,
    normalize_text,
)


GENERIC_FINE_QUERIES = {
    "fine",
    "fine?",
    "fine amount",
    "fine amount?",
    "penalty",
    "penalty?",
    "jorimana",
    "jorimana koto",
    "jorimana koto?",
    "জরিমানা",
    "জরিমানা কত",
    "জরিমানা কত?",
    "দণ্ড",
    "শাস্তি",
    "শাস্তি কত",
    "শাস্তি কত?",
}

CURRENT_LAW_CUES = (
    "২০২৬",
    "2026",
    "বর্তমান আইন",
    "বর্তমানে কার্যকর",
    "এখনকার আইন",
    "latest law",
    "current law",
    "as of today",
)



# Preliminary legal-domain filter.
# This is not a complete semantic relevance validator.

LEGAL_TOPIC_CUES = (
    "মোটরযান",
    "গাড়ি",
    "গাড়ি",
    "বাস",
    "মোটরসাইকেল",
    "ড্রাইভিং",
    "লাইসেন্স",
    "রেজিস্ট্রেশন",
    "নিবন্ধন",
    "ফিটনেস",
    "সনদ",
    "পারমিট",
    "জরিমানা",
    "দণ্ড",
    "শাস্তি",
    "সড়ক",
    "সড়ক",
    "ট্রাফিক",
    "আর্থিক সহায়তা তহবিল",
    "আর্থিক সহায়তা তহবিল",
    "registration",
    "license",
    "licence",
    "fitness",
    "permit",
    "traffic",
    "vehicle",
    "motorcycle",
    "helmet",
)

AMBIGUOUS_DOCUMENT_CUES = (
    "কাগজপত্র",
    "vehicle papers",
    "car papers",
)

# Banglish-English helmet retrieval is not yet
# sufficiently tested against the candidate corpus.
UNSUPPORTED_QUERY_CUES = (
    "helmet",
    "helmat",
    "halmet",
)



# ==========================================
# LEGAL QUESTION INTENT DETECTION
# ==========================================

import re


def detect_legal_intent(question: str) -> str:
    """
    Classify the wording of a legal question.

    This is rule-based intent detection.
    It does not verify legal facts.
    """

    if not isinstance(question, str):
        raise TypeError("Question must be text")

    query = normalize_text(question)

    if not query:
        raise ValueError("Question cannot be empty")

    # Explicit punishment-related questions.
    punishment_cues = (
        "জরিমানা",
        "অর্থদণ্ড",
        "দণ্ড",
        "শাস্তি",
        "কারাদণ্ড",
        "fine",
        "penalty",
        "punishment",
        "jorimana",
        "shasti",
        "koto taka",
        "jail",
    )

    if any(cue in query for cue in punishment_cues):
        return "punishment"

    # Specific section explanation.
    section_patterns = (
        r"ধারা\s*[০-৯0-9]+",
        r"section\s*[0-9]+",
    )

    if any(
        re.search(pattern, query)
        for pattern in section_patterns
    ):
        return "section_explanation"

    # Procedures, requirements and applications.
    requirement_cues = (
        "নিয়ম",
        "নিয়ম",
        "কীভাবে",
        "কিভাবে",
        "পদ্ধতি",
        "আবেদন",
        "নবায়ন",
        "নবায়ন",
        "প্রদান",
        "প্রয়োজন",
        "প্রয়োজন",
        "করার",
        "renewal",
        "renew",
        "apply",
        "application",
        "procedure",
        "requirement",
        "how to",
    )

    if any(cue in query for cue in requirement_cues):
        return "legal_requirement"

    return "general_legal_question"



def _is_banglish_transport_topic(query: str) -> bool:
    """
    Recognize narrowly defined English/Banglish
    transport-permit expressions.

    Requires both a road-transport context and
    a permit-related expression.

    Does not certify relevance or legal validity.
    """

    transport_context = re.search(
        r"(?<!\\w)(?:bus|vehicle|truck|gari|"
        r"transport)(?!\\w)",
        query,
    )

    permit_context = re.search(
        r"(?<!\\w)(?:route permission|route permit|"
        r"road permit)(?!\\w)",
        query,
    )

    return bool(
        transport_context
        and permit_context
    )


class LegalEvidenceGuard2018:

    def __init__(self):
        self.retriever = LegalRAG2018()

    def retrieve(self, question: str, top_k: int = 5) -> dict:

        if not isinstance(question, str):
            raise TypeError("Question must be text")

        question = question.strip()

        if not question:
            raise ValueError("Question cannot be empty")

        normalized = normalize_text(question)

        common = {
            "source_scope": "Road Transport Act 2018 only",
            "dataset_status": "CANDIDATE_PARTIAL_SOURCE_REVIEW",
            "production_approved": False,
            "answer_verified": False,
            "legal_conclusion_generated": False,
        }

        # Do not use the 2018 candidate to certify current law.
        if any(cue in normalized for cue in CURRENT_LAW_CUES):
            return {
                **common,
                "status": "outside_2018_scope",
                "message": (
                    "This candidate corpus cannot establish "
                    "the currently applicable law."
                ),
                "results": [],
            }

        # Ask for offence context instead of selecting a random fine.
        if normalized in GENERIC_FINE_QUERIES:
            return {
                **common,
                "status": "needs_offence_details",
                "message": (
                    "Please specify the traffic offence "
                    "before checking its punishment."
                ),
                "results": [],
            }

        # A generic documents question is underspecified.
        if any(
            cue in normalized
            for cue in AMBIGUOUS_DOCUMENT_CUES
        ):
            return {
                **common,
                "status": "needs_offence_details",
                "message": (
                    "Please specify which document is "
                    "missing: registration certificate, "
                    "driving licence, fitness certificate "
                    "or another document."
                ),
                "results": [],
            }

        # Reject queries without a recognizable legal topic.
        if not (
            any(
                cue in normalized
                for cue in LEGAL_TOPIC_CUES
            )
            or _is_banglish_transport_topic(normalized)
        ):
            return {
                **common,
                "status": "no_retrieval_match",
                "message": (
                    "The question is not recognized as "
                    "a Road Transport Act 2018 topic."
                ),
                "results": [],
            }

        # Avoid implying that weakly supported
        # English/Banglish helmet matches are evidence.
        if any(
            cue in normalized
            for cue in UNSUPPORTED_QUERY_CUES
        ):
            return {
                **common,
                "status": "no_retrieval_match",
                "message": (
                    "Reliable candidate evidence was "
                    "not established for this wording."
                ),
                "results": [],
            }

        hits = self.retriever.search(
            question,
            top_k=top_k,
        )

        if not hits:
            return {
                **common,
                "status": "no_retrieval_match",
                "message": (
                    "No matching candidate evidence was retrieved."
                ),
                "results": [],
            }

        return {
            **common,
            "status": "candidate_evidence_only",
            "message": (
                "Retrieved passages are candidates for review, "
                "not verified legal conclusions."
            ),
            "results": hits,
        }


# ==========================================
# INTENT-AWARE CANDIDATE EVIDENCE
# ==========================================

def retrieve_intent_evidence_2018(
    question: str,
    top_k: int = 5,
) -> dict:
    """
    Combine legal intent and retrieved candidate evidence.

    Only one explicit offence-penalty relationship is
    currently supported: registration rule 16(1)
    and punishment provision 72.

    Does not establish currently applicable law.
    """

    guard = LegalEvidenceGuard2018()

    result = guard.retrieve(
        question,
        top_k=top_k,
    )

    result["intent"] = detect_legal_intent(question)
    result["linked_provisions"] = []
    result["mapping_status"] = "not_evaluated"

    if result["status"] != "candidate_evidence_only":
        return result

    if result["intent"] != "punishment":
        return result

    query = normalize_text(question)

    registration_cues = (
        "রেজিস্ট্রেশন",
        "নিবন্ধন",
        "registration",
    )

    missing_certificate_cues = (
        "ব্যতীত",
        "ছাড়া",
        "ছাড়া",
        "chara",
        "without",
    )

    driving_cues = (
        "চালা",
        "গাড়ি",
        "গাড়ি",
        "মোটরযান",
        "gari",
        "drive",
    )

    registration_offence_question = (
        any(cue in query for cue in registration_cues)
        and any(
            cue in query
            for cue in missing_certificate_cues
        )
        and any(cue in query for cue in driving_cues)
    )

    if not registration_offence_question:
        result["mapping_status"] = "no_supported_mapping"
        return result

    from src.odhikar.legal_penalty_mapping_2018 import (
        registration_penalty_candidate_2018,
    )

    try:
        mapping = registration_penalty_candidate_2018()

    except (ValueError, OSError, UnicodeError):
        result["mapping_status"] = "evidence_validation_failed"
        return result

    result["linked_provisions"] = [
        {
            "role": "underlying_rule",
            "section": 16,
            "subsection": 1,
            "text": mapping["rule_evidence"],
            "citation": mapping["rule_citation"],
        },
        {
            "role": "punishment_provision",
            "section": 72,
            "text": mapping["penalty_evidence"],
            "citation": mapping["penalty_citation"],
        },
    ]

    result["mapping_status"] = "candidate_mapping_found"

    # Preserve all restrictions.
    result["production_approved"] = False
    result["answer_verified"] = False
    result["legal_conclusion_generated"] = False

    return result


# ==========================================
# CONSERVATIVE OFFENCE IDENTIFICATION
# ==========================================

def identify_supported_offence_2018(
    question: str,
) -> str | None:
    """
    Conservatively identify a supported candidate
    offence using clause-local evidence.

    Return None for ambiguity, contradictory
    statements, unsupported cases or prohibitions.

    This is not legal verification.
    """

    if not isinstance(question, str):
        raise TypeError("Question must be text.")

    query = normalize_text(question)

    if not query or len(query) > 2000:
        raise ValueError(
            "Question must contain 1-2000 characters."
        )

    # Scope limits must not be bypassed by routing.
    if re.search(r"(?<![0-9০-৯])(?:202[0-9]|২০২[০-৯])(?![0-9০-৯])", query):
        return None

    def has(text, *cues):
        return any(cue in text for cue in cues)

    # Separate independent statements before
    # interpreting missing-document language.
    clauses = re.split(
        r"\s*(?:কিন্তু|তবে|অথচ|but|however|,|।|;)\s*",
        query,
    )

    found = set()

    for clause in clauses:
        if not clause.strip():
            continue

        # Reject explicit prohibition/explanation
        # rather than reporting an actual offence.
        if has(
            clause,
            "যাবে না",
            "যাইবে না",
            "পারবে না",
            "পারিবে না",
            "উচিত নয়",
            "উচিত নয়",
            "not allowed",
            "prohibited",
        ):
            return None

        # Do not convert lost/fake documents into
        # missing-certificate offence allegations.
        if has(
            clause,
            "নকল", "ভুয়া", "ভুয়া",
            "জাল", "বিকৃত",
            "হারিয়ে", "হারিয়ে",
            "চুরি", "fake", "forged",
            "lost", "stolen",
        ):
            return None

        missing = has(
            clause,
            "নেই", "না থাক",
            "ব্যতীত", "ছাড়া", "ছাড়া",
            "বিহীন", "without", "missing",
            "chara", "expired",
            "মেয়াদ শেষ", "মেয়াদ শেষ",
            "মেয়াদ উত্তীর্ণ", "মেয়াদ উত্তীর্ণ",
        )

        if not missing:
            continue

        registration_topic = has(
            clause,
            "রেজিস্ট্রেশন",
            "নিবন্ধন",
            "registration",
        )

        fitness_topic = has(
            clause,
            "ফিটনেস", "fitness",
        )

        route_topic = has(
            clause,
            "রুট পারমিট",
            "route permit",
            "route permission",
            "road permit",
        ) or (
            has(clause, "পারমিট", "permit")
            and has(
                clause,
                "পরিবহন", "পরিবহণ",
                "bus", "বাস",
            )
        )

        # When several document types share the
        # same missing cue, abstain rather than
        # assigning the absence to only one.
        topics = sum((
            bool(registration_topic),
            bool(fitness_topic),
            bool(route_topic),
        ))

        if topics > 1:
            return None

        # Mixed positive/negative assertions in
        # one clause are not safe to classify.
        if has(clause, "আছে", "present", "valid"):
            return None

        if registration_topic:
            explicit_document = has(
                clause,
                "সনদ",
                "certificate",
                "paper",
                "registration chara",
                "registration without",
                "without registration",
            )

            if explicit_document:
                found.add(
                    "registration_certificate_missing"
                )

        elif fitness_topic:
            if not has(
                clause,
                "fitness center",
                "fitness centre",
                "জিম",
            ):
                found.add(
                    "fitness_certificate_missing_or_expired"
                )

        elif route_topic:
            found.add("route_permit_missing")

    if len(found) != 1:
        return None

    return next(iter(found))
