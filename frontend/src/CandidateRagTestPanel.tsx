import { useState } from "react";
import { candidateRagApi, type CandidateRagResult } from "./api/client";

export default function CandidateRagTestPanel() {
  const [question, setQuestion] = useState(
    "?????? ????? ????? ??? ??? ?? ???????"
  );
  const [result, setResult] = useState<CandidateRagResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function testRag() {
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await candidateRagApi.lookup(question);
      setResult(response);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "RAG test failed."
      );
    } finally {
      setLoading(false);
    }
  }

  const evidence = result?.evidence;
  const mapping =
    evidence &&
    typeof evidence === "object" &&
    "candidate_rule_penalty_mapping" in evidence
      ? evidence.candidate_rule_penalty_mapping
      : null;

  return (
    <section
      style={{
        maxWidth: 760,
        margin: "24px auto",
        padding: 20,
        border: "1px solid #d1d5db",
        borderRadius: 8,
        background: "#ffffff",
        color: "#111827",
      }}
    >
      <h2>2018 Gazette RAG ? Development Test</h2>

      <p>
        Experimental candidate evidence only.
        Not verified current law or legal advice.
      </p>

      <label htmlFor="candidate-rag-question">
        Legal question
      </label>

      <textarea
        id="candidate-rag-question"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        rows={3}
        maxLength={2000}
        style={{
          width: "100%",
          display: "block",
          marginTop: 8,
          padding: 10,
        }}
      />

      <button
        type="button"
        onClick={testRag}
        disabled={loading || !question.trim()}
        style={{
          marginTop: 12,
          padding: "10px 18px",
          cursor: "pointer",
        }}
      >
        {loading ? "Testing..." : "Test Gazette RAG"}
      </button>

      {error && (
        <p role="alert" style={{ color: "#b91c1c" }}>
          {error}
        </p>
      )}

      {result && (
        <div style={{ marginTop: 20 }}>
          <p><strong>Status:</strong> {result.status}</p>
          <p><strong>Tool:</strong> {result.tool_used ?? "None"}</p>
          <p>
            <strong>Production approved:</strong>{" "}
            {String(result.production_approved)}
          </p>

          {mapping !== null && (
            <>
              <h3>Candidate rule and penalty mapping</h3>
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {JSON.stringify(mapping, null, 2)}
              </pre>
            </>
          )}

          <h3>Full candidate response</h3>
          <pre
            style={{
              maxHeight: 360,
              overflow: "auto",
              padding: 12,
              background: "#f3f4f6",
              whiteSpace: "pre-wrap",
              overflowWrap: "anywhere",
            }}
          >
            {JSON.stringify(result, null, 2)}
          </pre>
        </div>
      )}
    </section>
  );
}
