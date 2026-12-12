import { useState, type FormEvent } from "react";
import { useAskQuestion } from "../hooks/useRag";
import { StatusBadge } from "../components/StatusBadge";

export function PlaygroundPage() {
  const [question, setQuestion] = useState("");
  const askQuestion = useAskQuestion();

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!question.trim()) return;
    askQuestion.mutate({ question });
  }

  const response = askQuestion.data;

  return (
    <div>
      <h1>RAG Playground</h1>
      <p className="muted">
        Calls <code>POST /api/v1/rag/ask</code> directly against the live backend - the answer,
        status, citations, and timing below are exactly what that call returned, written to{" "}
        <code>rag_requests</code> at the same time (see Trace Explorer).
      </p>

      <form onSubmit={handleSubmit} className="playground-form">
        <textarea
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Can an inactive dealer submit a loan application?"
          rows={3}
        />
        <button type="submit" disabled={askQuestion.isPending || !question.trim()}>
          {askQuestion.isPending ? "Asking..." : "Ask"}
        </button>
      </form>

      {askQuestion.isError && (
        <p className="error-text">
          Error: {askQuestion.error instanceof Error ? askQuestion.error.message : "Request failed."}
        </p>
      )}

      {response && (
        <div className="playground-result">
          <div className="result-header">
            <StatusBadge status={response.status} />
            {response.requires_human_review && (
              <span className="muted">
                {" "}
                requires human review{response.review_reason ? `: ${response.review_reason}` : ""}
              </span>
            )}
          </div>
          <p>{response.answer}</p>

          <h3>Citations ({response.citations.length})</h3>
          {response.citations.length === 0 ? (
            <p className="muted">No citations - nothing was grounded in retrieved evidence.</p>
          ) : (
            <ul>
              {response.citations.map((citation) => (
                <li key={citation.chunk_id}>
                  <strong>{citation.document_id}</strong> ({citation.policy_version}) -{" "}
                  {citation.source}
                </li>
              ))}
            </ul>
          )}

          <h3>Retrieved chunks ({response.retrieved_chunks.length})</h3>
          <table>
            <thead>
              <tr>
                <th>Rank</th>
                <th>Document</th>
                <th>Score</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {response.retrieved_chunks.map((chunk) => (
                <tr key={chunk.chunk_id}>
                  <td>{chunk.rank}</td>
                  <td>{chunk.document_id}</td>
                  <td>{chunk.score.toFixed(3)}</td>
                  <td>{chunk.source}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <p className="muted">
            Tokens: {response.prompt_tokens ?? "n/a"} prompt / {response.completion_tokens ?? "n/a"}{" "}
            completion (null under mock providers - never a fabricated number). Request id:{" "}
            <code>{response.request_id}</code>
          </p>
        </div>
      )}
    </div>
  );
}
