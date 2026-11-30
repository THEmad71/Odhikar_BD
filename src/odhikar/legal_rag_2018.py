"""Offline, candidate-only Road Transport Act 2018 text retriever.

No Gemini, database, network, legal conclusion, or production approval.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

CORPUS_PATH = (
    Path(__file__).resolve().parent
    / "legal_corpus"
    / "road_transport_act_2018_rag_candidate_v4.jsonl"
)
EXPECTED_PDF_HASH = (
    "1550b97f3406008fa99708826999539c3ab64aa"
    "510ba0e4d57140f9ff30eeb9a"
)
EXPECTED_RECORDS = 177
CANDIDATE_STATUS = "CANDIDATE_PARTIAL_SOURCE_REVIEW"
SOURCE_PDF_NAME = "road_transport_act_2018_OFFICIAL_SOURCE.pdf"

LEGAL_QUERY_ALIASES = {
    "driving license": "ড্রাইভিং লাইসেন্স",
    "driving licence": "ড্রাইভিং লাইসেন্স",
    "driver license": "ড্রাইভিং লাইসেন্স",
    "driver licence": "ড্রাইভিং লাইসেন্স",
    "driving license renewal": "ড্রাইভিং লাইসেন্স নবায়ন",
    "license renewal": "লাইসেন্স নবায়ন",
    "licence renewal": "লাইসেন্স নবায়ন",
    "registration chara gari chalale": "রেজিস্ট্রেশন সনদ ব্যতীত মোটরযান চালাইতে",
    "registration chara": "রেজিস্ট্রেশন সনদ ব্যতীত",
    "নিবন্ধন সনদ ছাড়া": "রেজিস্ট্রেশন সনদ ব্যতীত",
    "নিবন্ধন সনদ ছাড়া": "রেজিস্ট্রেশন সনদ ব্যতীত",
    "registration": "রেজিস্ট্রেশন",
    "fitness certificate": "ফিটনেস সনদ",
    "fitness sonod": "ফিটনেস সনদ",
    "route permit": "রুট পারমিট",
    "road permit": "রুট পারমিট",
    "fine": "জরিমানা দণ্ড",
    "jorimana": "জরিমানা",
    "dondo": "দণ্ড",
    "arthik sohayota tohabil": "আর্থিক সহায়তা তহবিল",
    'রেজিস্ট্রেশন সনদ নেই': 'রেজিস্ট্রেশন সনদ ব্যতীত মোটরযান',
    'নিবন্ধন': 'রেজিস্ট্রেশন',
    'driving without registration paper': 'রেজিস্ট্রেশন সনদ ব্যতীত মোটরযান চালাইতে',
    'expired fitness': 'মেয়াদ উত্তীর্ণ ফিটনেস সনদ',
    'fitness gari': 'ফিটনেস মোটরযান',
    'route permission': 'রুট পারমিট',
    'bus route': 'পরিবহণযান রুট পারমিট',
    'chara cholche': 'ব্যতীত পরিবহণযান ব্যবহার',
}


def normalize_text(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("Text must be a string")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def make_ngrams(value: str) -> Counter:
    text = normalize_text(value)
    counts = Counter()
    for size in (2, 3, 4):
        for index in range(len(text) - size + 1):
            gram = text[index:index + size]
            if gram.strip():
                counts[gram] += 1
    return counts


def extract_heading(text: str) -> str:
    clean = text.lstrip()
    if not clean or clean.startswith("["):
        return ""
    return clean.splitlines()[0][:250]


def expand_legal_query(query: str) -> str:
    normalized = normalize_text(query)
    expanded = [query]
    seen: set[str] = set()
    for alias, bangla in LEGAL_QUERY_ALIASES.items():
        pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
        if re.search(pattern, normalized) and bangla not in seen:
            expanded.append(bangla)
            seen.add(bangla)
    return " ".join(expanded)


def registration_rule_boost(query: str, record: dict) -> float:
    expanded = normalize_text(expand_legal_query(query))
    text = normalize_text(record["text"])
    registration_cues = (
        "registration chara", "নিবন্ধন সনদ ছাড়া",
        "নিবন্ধন সনদ ছাড়া", "রেজিস্ট্রেশন সনদ ব্যতীত",
    )
    driving_cues = ("চালানো", "চালাইতে", "chalale", "drive")
    if not (
        any(cue in expanded for cue in registration_cues)
        and any(cue in expanded for cue in driving_cues)
    ):
        return 0.0
    if all(
        cue in text
        for cue in ("রেজিস্ট্রেশন সনদ ব্যতীত", "চালাইতে", "অনুমতি প্রদান")
    ):
        return 0.15  # Ranking heuristic, NOT a probability or legal confidence.
    return 0.0


def load_corpus(path: Path = CORPUS_PATH) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"2018 RAG dataset not found: {path}")

    records: list[dict] = []
    with path.open(encoding="utf-8-sig") as file:
        for number, line in enumerate(file, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at line {number}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected JSON object at line {number}")
            records.append(record)

    if len(records) != EXPECTED_RECORDS:
        raise ValueError(f"Expected {EXPECTED_RECORDS} records; found {len(records)}")

    required = {
        "chunk_id", "section", "page_start", "page_end", "source_title",
        "source_gazette_pdf", "source_pdf_sha256", "text",
        "verification_status", "production_approved",
    }
    seen_ids: set[str] = set()
    for index, record in enumerate(records):
        missing = required.difference(record)
        if missing:
            raise ValueError(f"Record {index} missing {sorted(missing)}")
        chunk_id = record["chunk_id"]
        if not isinstance(chunk_id, str) or not chunk_id or chunk_id in seen_ids:
            raise ValueError(f"Invalid or duplicate chunk ID: {chunk_id!r}")
        seen_ids.add(chunk_id)
        if type(record["section"]) is not int or not 0 <= record["section"] <= 126:
            raise ValueError(f"Invalid section: {chunk_id}")
        start, end = record["page_start"], record["page_end"]
        if type(start) is not int or type(end) is not int or not 1 <= start <= end <= 47:
            raise ValueError(f"Invalid PDF page range: {chunk_id}")
        if not isinstance(record["text"], str) or not record["text"].strip():
            raise ValueError(f"Empty or invalid text: {chunk_id}")
        if not isinstance(record["source_title"], str) or not record["source_title"].strip():
            raise ValueError(f"Invalid source title: {chunk_id}")
        if record["source_gazette_pdf"] != SOURCE_PDF_NAME:
            raise ValueError(f"Unexpected source PDF: {chunk_id}")
        source_hash = record["source_pdf_sha256"]
        if not isinstance(source_hash, str) or source_hash.lower() != EXPECTED_PDF_HASH:
            raise ValueError(f"Unexpected source hash metadata: {chunk_id}")
        if record["verification_status"] != CANDIDATE_STATUS:
            raise ValueError(f"Unexpected verification status: {chunk_id}")
        if record["production_approved"] is not False:
            raise ValueError(f"Unexpected production approval: {chunk_id}")
    # Note: validates recorded PDF hash metadata, not the PDF's actual bytes.
    return records


class LegalRAG2018:
    def __init__(self, path: Path = CORPUS_PATH):
        self.path = Path(path)
        self.records = load_corpus(self.path)
        self.document_counts: list[Counter] = []
        self.document_frequency: Counter = Counter()
        for record in self.records:
            counts = make_ngrams(record["text"])
            self.document_counts.append(counts)
            self.document_frequency.update(counts.keys())
        total = len(self.records)
        self.idf = {
            gram: math.log((total + 1) / (count + 1)) + 1.0
            for gram, count in self.document_frequency.items()
        }
        self.document_vectors: list[dict] = []
        self.document_norms: list[float] = []
        for counts in self.document_counts:
            vector = {
                gram: (1 + math.log(count)) * self.idf[gram]
                for gram, count in counts.items()
            }
            self.document_vectors.append(vector)
            self.document_norms.append(
                math.sqrt(sum(weight * weight for weight in vector.values()))
            )

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        if not isinstance(query, str):
            raise TypeError("Query must be a string")
        query = query.strip()
        if not query:
            raise ValueError("Query cannot be empty")
        if len(query) > 2000:
            raise ValueError("Query is too long")
        if type(top_k) is not int or not 1 <= top_k <= 10:
            raise ValueError("top_k must be 1 to 10")

        counts = make_ngrams(expand_legal_query(query))
        query_vector = {
            gram: (1 + math.log(count)) * self.idf[gram]
            for gram, count in counts.items() if gram in self.idf
        }
        query_norm = math.sqrt(sum(weight * weight for weight in query_vector.values()))
        if query_norm == 0:
            return []
        scored: list[tuple[float, int]] = []
        for index, record in enumerate(self.records):
            norm = self.document_norms[index]
            if not norm:
                continue
            vector = self.document_vectors[index]
            dot = sum(weight * vector.get(gram, 0) for gram, weight in query_vector.items())
            similarity = dot / (query_norm * norm)
            if similarity <= 0:
                continue
            score = similarity + registration_rule_boost(query, record)
            scored.append((score, index))
        scored.sort(key=lambda pair: (-pair[0], pair[1]))

        # ODHIKAR_LINKED_PENALTY_RETRIEVAL_V1
        from src.odhikar.legal_penalty_mapping_2018 import (
            penalty_candidate_2018,
        )

        normalized_query = normalize_text(query)

        offence_map = {
            "registration_certificate_missing": (
                "registration", "????????????", "???????"
            ),
            "fitness_certificate_missing_or_expired": (
                "fitness", "??????"
            ),
            "route_permit_missing": (
                "route permit", "??? ??????"
            ),
        }

        matching_keys = [
            key for key, aliases in offence_map.items()
            if any(alias in normalized_query for alias in aliases)
        ]

        if len(matching_keys) == 1:
            try:
                mapping = penalty_candidate_2018(
                    matching_keys[0],
                    records=self.records,
                )

                priority_ids = [
                    mapping["rule_citation"]["chunk_id"],
                    mapping["penalty_citation"]["chunk_id"],
                ]

                original_scores = dict(
                    (index, score) for score, index in scored
                )

                priority_indices = [
                    index
                    for chunk_id in priority_ids
                    for index, record in enumerate(self.records)
                    if record["chunk_id"] == chunk_id
                ]

                if len(priority_indices) == 2:
                    scored = [
                        (original_scores.get(index, 0.0), index)
                        for index in priority_indices
                    ] + [
                        (score, index)
                        for score, index in scored
                        if index not in priority_indices
                    ]

            except (ValueError, OSError, KeyError, TypeError):
                # Keep ordinary candidate retrieval.
                # Never approve unverified evidence.
                pass

        hits = []
        for score, index in scored[:top_k]:
            record = self.records[index]
            hits.append({
                "chunk_id": record["chunk_id"],
                "section": record["section"],
                "page_start": record["page_start"],
                "page_end": record["page_end"],
                "source_title": record["source_title"],
                "source_gazette_pdf": record["source_gazette_pdf"],
                "source_pdf_sha256": record["source_pdf_sha256"],
                "text": record["text"],
                "retrieval_score": round(score, 6),
                "verification_status": record["verification_status"],
                "production_approved": False,
                "answer_verified": False,
            })
        return hits


def group_hits_by_section(hits: list[dict]) -> list[dict]:
    """Group retrieved hits; retain each text and citation without fetching omitted chunks."""
    grouped: dict[int, dict] = {}
    for hit in hits:
        section = hit["section"]
        if section not in grouped:
            grouped[section] = {
                "section": section,
                "retrieval_score": hit["retrieval_score"],
                "chunk_count": 0,
                "chunks": [],
                "production_approved": False,
                "answer_verified": False,
            }
        group = grouped[section]
        group["chunk_count"] += 1
        group["retrieval_score"] = max(group["retrieval_score"], hit["retrieval_score"])
        group["chunks"].append({
            "chunk_id": hit["chunk_id"],
            "text": hit["text"],
            "page_start": hit["page_start"],
            "page_end": hit["page_end"],
            "source_title": hit["source_title"],
            "source_gazette_pdf": hit["source_gazette_pdf"],
            "source_pdf_sha256": hit["source_pdf_sha256"],
            "verification_status": hit["verification_status"],
        })
    return list(grouped.values())


def get_full_section_evidence(section: int, records: list[dict] | None = None) -> dict:
    """Return all candidate chunks for one section, in original corpus order."""
    if type(section) is not int or not 1 <= section <= 126:
        raise ValueError("Section must be an integer from 1 to 126")
    if records is None:
        records = load_corpus()
    chunks = [record for record in records if record["section"] == section]
    evidence = [{
        "chunk_id": record["chunk_id"],
        "section": record["section"],
        "text": record["text"],
        "page_start": record["page_start"],
        "page_end": record["page_end"],
        "source_title": record["source_title"],
        "source_gazette_pdf": record["source_gazette_pdf"],
        "source_pdf_sha256": record["source_pdf_sha256"],
        "verification_status": record["verification_status"],
        "production_approved": False,
        "answer_verified": False,
    } for record in chunks]
    return {
        "status": "candidate_section_found" if evidence else "section_not_found",
        "section": section,
        "chunk_count": len(evidence),
        "chunks": evidence,
        "production_approved": False,
        "answer_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline 2018 Gazette candidate retriever")
    parser.add_argument("--query", required=True)
    parser.add_argument("--top", type=int, default=3)
    args = parser.parse_args()
    result = {
        "source_scope": "Road Transport Act 2018 only",
        "dataset_status": CANDIDATE_STATUS,
        "production_approved": False,
        "answer_generated": False,
        "answer_verified": False,
        "query": args.query,
        "results": LegalRAG2018().search(args.query, args.top),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
