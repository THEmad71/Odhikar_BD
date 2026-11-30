"""
Odhikar BD - Candidate Penalty Mapping (2018)

Offline evidence validation only.
NOT verified against the original Gazette PDF.
NOT verified as currently applicable law.
"""

import re

from src.odhikar.legal_rag_2018 import (
    load_corpus,
    normalize_text,
)

BANGLA_DIGITS = str.maketrans(
    "০১২৩৪৫৬৭৮৯",
    "0123456789",
)

OFFENCE_SPECS = {
    "registration_certificate_missing": {
        "rule_section": 16,
        "rule_subsection": 1,
        "penalty_section": 72,
        "amount_thousands": 50,
        "amount_words": "পঞ্চাশ",
        "months": 6,
        "months_words": "ছয়",
        "rule_cues": (
            "১৬। মোটরযান রেজিস্ট্রেশন",
            "(১)",
            "রেজিস্ট্রেশন সনদ ব্যতীত",
            "চালাইতে",
            "অনুমতি প্রদান",
        ),
        "penalty_cues": (
            "রেজিস্ট্রেশন",
            "বিধান লঙ্ঘন",
        ),
    },
    "fitness_certificate_missing_or_expired": {
        "rule_section": 25,
        "rule_subsection": 1,
        "penalty_section": 75,
        "amount_thousands": 25,
        "amount_words": "পঁচিশ",
        "months": 6,
        "months_words": "ছয়",
        "rule_cues": (
            "২৫। মোটরযানের ফিটনেস",
            "(১)",
            "ফিটনেস সনদ ব্যতীত",
            "মেয়াদ উত্তীর্ণ",
            "চালনা",
        ),
        "penalty_cues": (
            "ফিটনেস সনদ ব্যতীত",
            "বিধান লঙ্ঘন",
        ),
    },
    "route_permit_missing": {
        "rule_section": 28,
        "rule_subsection": 1,
        "penalty_section": 77,
        "amount_thousands": 20,
        "amount_words": "বিশ",
        "months": 3,
        "months_words": "তিন",
        "rule_cues": (
            "২৮। রুট পারমিট",
            "(১)",
            "রুট পারমিট ব্যতীত",
            "পরিবহণযান",
            "পাবলিক প্লেসে",
        ),
        "penalty_cues": (
            "রুট পারমিট ব্যতীত",
            "বিধান লঙ্ঘন",
        ),
    },
}


def _citation(record):
    return {
        "chunk_id": record["chunk_id"],
        "section": record["section"],
        "page_start": record["page_start"],
        "page_end": record["page_end"],
        "source_gazette_pdf": record[
            "source_gazette_pdf"
        ],
        "source_pdf_sha256": record[
            "source_pdf_sha256"
        ],
    }


def _to_int(value):
    return int(value.translate(BANGLA_DIGITS))


def _unique_evidence(records, section, cues):
    matches = [
        record
        for record in records
        if record["section"] == section
        and all(
            cue in normalize_text(record["text"])
            for cue in cues
        )
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Section {section}: expected exactly "
            f"one matching evidence chunk; "
            f"found {len(matches)}."
        )

    return matches[0]


def _validate_penalty(record, spec):
    text = normalize_text(record["text"])

    section = spec["penalty_section"]
    rule_section = spec["rule_section"]

    expected_prefix = (
        str(section).translate(
            str.maketrans(
                "0123456789",
                "০১২৩৪৫৬৭৮৯",
            )
        )
        + "।"
    )

    if not text.startswith(expected_prefix):
        raise ValueError(
            "Punishment section heading mismatch."
        )

    heading, separator, body = text.partition("—")

    if not separator or not body.strip():
        raise ValueError(
            "Missing punishment heading/body separator."
        )

    references = re.findall(
        r"ধারা\s*([০-৯0-9]+)",
        text,
    )

    numbers = [
        _to_int(value)
        for value in references
    ]

    if numbers != [rule_section, rule_section]:
        raise ValueError(
            "Missing, extra or conflicting "
            f"cross-references: {numbers}"
        )

    if not all(
        cue in text
        for cue in spec["penalty_cues"]
    ):
        raise ValueError(
            "Expected punishment description missing."
        )

    if (
        "উক্ত লঙ্ঘন হইবে একটি অপরাধ"
        not in body
    ):
        raise ValueError(
            "Punishment offence statement missing."
        )

    if (
        spec["rule_subsection"] == 1
        and section == 77
        and "উপ-ধারা (১)" not in body
    ):
        raise ValueError(
            "Route permit subsection 28(1) missing."
        )

    fine_matches = re.findall(
        r"অনধিক\s+([০-৯0-9]+)\s*"
        r"\(\s*([^()]*)\s*\)\s*"
        r"হাজার\s+টাকা\s+অর্থদণ্ড",
        body,
    )

    if len(fine_matches) != 1:
        raise ValueError(
            "Fine expression missing or ambiguous."
        )

    fine_number, fine_words = fine_matches[0]

    if (
        _to_int(fine_number)
        != spec["amount_thousands"]
        or fine_words.strip()
        != spec["amount_words"]
    ):
        raise ValueError(
            "Candidate fine numeral/words mismatch."
        )

    imprisonment = re.findall(
        r"অনধিক\s+([০-৯0-9]+)\s*"
        r"\(\s*([^()]*)\s*\)\s*"
        r"মাসের\s+কারাদণ্ড",
        body,
    )

    if len(imprisonment) != 1:
        raise ValueError(
            "Imprisonment expression missing."
        )

    months, months_words = imprisonment[0]

    if (
        _to_int(months) != spec["months"]
        or months_words.strip()
        != spec["months_words"]
    ):
        raise ValueError(
            "Candidate imprisonment duration mismatch."
        )

    return spec["amount_thousands"] * 1000


def penalty_candidate_2018(
    offence_key: str,
    records: list[dict] | None = None,
) -> dict:
    """
    Validate one explicitly configured candidate mapping.

    Raises ValueError for unknown offences,
    incomplete evidence or contradictory text.
    """

    if offence_key not in OFFENCE_SPECS:
        raise ValueError(
            f"Unsupported offence key: {offence_key!r}"
        )

    spec = OFFENCE_SPECS[offence_key]

    if records is None:
        records = load_corpus()

    rule = _unique_evidence(
        records,
        spec["rule_section"],
        spec["rule_cues"],
    )

    penalty = _unique_evidence(
        records,
        spec["penalty_section"],
        (
            str(spec["penalty_section"]).translate(
                str.maketrans(
                    "0123456789",
                    "০১২৩৪৫৬৭৮৯",
                )
            ) + "।",
        ),
    )

    max_fine = _validate_penalty(
        penalty,
        spec,
    )

    return {
        "status": "candidate_mapping_found",
        "source_scope": "Road Transport Act 2018",
        "offence_key": offence_key,
        "rule_section": spec["rule_section"],
        "rule_subsection": spec["rule_subsection"],
        "penalty_section": spec["penalty_section"],
        "candidate_max_fine_bdt": max_fine,
        "maximum_fine_verified": False,
        "current_law_verified": False,
        "claim_legality_verified": False,
        "production_approved": False,
        "rule_evidence": rule["text"],
        "penalty_evidence": penalty["text"],
        "rule_citation": _citation(rule),
        "penalty_citation": _citation(penalty),
        "message": (
            "Explicit section cross-reference found "
            "in the 2018 candidate corpus. "
            "Independent Gazette verification and "
            "current-law review remain outstanding."
        ),
    }


def registration_penalty_candidate_2018() -> dict:
    """Backward-compatible existing public function."""
    return penalty_candidate_2018(
        "registration_certificate_missing"
    )


def fitness_penalty_candidate_2018() -> dict:
    return penalty_candidate_2018(
        "fitness_certificate_missing_or_expired"
    )


def route_permit_penalty_candidate_2018() -> dict:
    return penalty_candidate_2018(
        "route_permit_missing"
    )
