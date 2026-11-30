import copy
import json
import tempfile
import unittest

from pathlib import Path

from src.odhikar.legal_rag_2018 import (
    LegalRAG2018,
    load_corpus,
    expand_legal_query,
)


class TestLegalRAG2018(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.rag = LegalRAG2018()

    def test_record_count(self):
        self.assertEqual(len(self.rag.records), 177)

    def test_unique_chunk_ids(self):
        ids = [
            record["chunk_id"]
            for record in self.rag.records
        ]
        self.assertEqual(len(ids), len(set(ids)))

    def test_english_query_expansion(self):
        expanded = expand_legal_query(
            "driving license renewal"
        )
        self.assertIn("ড্রাইভিং লাইসেন্স", expanded)

    def test_fitness_retrieval(self):
        hits = self.rag.search(
            "fitness certificate",
            top_k=5,
        )
        self.assertIn(
            25,
            [hit["section"] for hit in hits],
        )

    def test_route_permit_retrieval(self):
        hits = self.rag.search(
            "route permit",
            top_k=5,
        )
        self.assertIn(
            28,
            [hit["section"] for hit in hits],
        )

    def test_license_retrieval(self):
        hits = self.rag.search(
            "driving license",
            top_k=5,
        )
        sections = {hit["section"] for hit in hits}
        self.assertTrue(
            sections.intersection({6, 10})
        )

    def test_source_citations(self):
        hits = self.rag.search(
            "fitness certificate",
            top_k=3,
        )

        self.assertTrue(hits)

        for hit in hits:
            self.assertLessEqual(
                hit["page_start"],
                hit["page_end"],
            )
            self.assertTrue(hit["source_pdf_sha256"])
            self.assertTrue(hit["text"])

    def test_candidate_not_production_approved(self):
        hits = self.rag.search(
            "route permit",
            top_k=3,
        )

        self.assertTrue(hits)

        for hit in hits:
            self.assertIs(
                hit["production_approved"],
                False,
            )
            self.assertIs(
                hit["answer_verified"],
                False,
            )

    def test_empty_query_rejected(self):
        with self.assertRaises(ValueError):
            self.rag.search("")

    def test_invalid_top_k_rejected(self):
        with self.assertRaises(ValueError):
            self.rag.search(
                "route permit",
                top_k=0,
            )

    def test_tampered_source_hash_rejected(self):
        records = copy.deepcopy(self.rag.records)
        records[0]["source_pdf_sha256"] = "0" * 64

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tampered.jsonl"

            with path.open(
                "w",
                encoding="utf-8",
            ) as file:
                for record in records:
                    file.write(
                        json.dumps(
                            record,
                            ensure_ascii=False,
                        ) + "\n"
                    )

            with self.assertRaises(ValueError):
                load_corpus(path)

    def test_production_flag_rejected(self):
        records = copy.deepcopy(self.rag.records)
        records[0]["production_approved"] = True

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tampered.jsonl"

            with path.open(
                "w",
                encoding="utf-8",
            ) as file:
                for record in records:
                    file.write(
                        json.dumps(
                            record,
                            ensure_ascii=False,
                        ) + "\n"
                    )

            with self.assertRaises(ValueError):
                load_corpus(path)


if __name__ == "__main__":
    unittest.main()
