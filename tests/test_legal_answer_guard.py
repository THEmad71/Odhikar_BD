import json
import unittest

from langchain_core.messages import ToolMessage

from src.odhikar.legal_answer_guard import (
    safe_candidate_response,
)


class CandidateAnswerGuardTests(unittest.TestCase):

    def make_message(self, payload):
        return ToolMessage(
            name="rag_lookup_traffic_offence_2018",
            tool_call_id="candidate-test",
            content=json.dumps(payload),
        )

    def test_candidate_output_has_no_llm_claim(self):
        message = self.make_message({
            "status": "candidate_evidence_only",
            "production_approved": False,
            "fine_amount_verified": False,
            "candidate_evidence": [
                {"chunk_id": "RTA2018-047"},
                {"chunk_id": "RTA2018-114"},
            ],
        })

        answer = safe_candidate_response([message])

        self.assertIn("RTA2018-047", answer)
        self.assertIn("RTA2018-114", answer)
        self.assertIn("NOT VERIFIED", answer)
        self.assertNotIn("Section 42", answer)

    def test_unapproved_metadata_required(self):
        message = self.make_message({
            "status": "candidate_evidence_only",
            "production_approved": True,
        })

        answer = safe_candidate_response([message])

        self.assertIn("approval is unclear", answer)

    def test_unknown_status_fails_closed(self):
        message = self.make_message({
            "status": "unexpected",
            "production_approved": False,
        })

        answer = safe_candidate_response([message])

        self.assertIn("Review required", answer)


if __name__ == "__main__":
    unittest.main()
