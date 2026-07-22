import { useState } from "react";
import { api } from "../api.js";

// Satisfies FR-07 (AI chat widget summarizes a selected article) and
// FR-08 (follow-up questions, with a live-web-search fallback baked into
// the backend response when the article alone doesn't answer it).
export default function AIPanel({ articleId }) {
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [askLoading, setAskLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleSummarize() {
    setSummaryLoading(true);
    setError(null);
    try {
      const result = await api.summarize(articleId);
      setSummary(result.answer);
    } catch (err) {
      setError(err.message || "Could not summarize this article.");
    } finally {
      setSummaryLoading(false);
    }
  }

  async function handleAsk(e) {
    e.preventDefault();
    if (!question.trim()) return;
    setAskLoading(true);
    setError(null);
    try {
      const result = await api.ask(articleId, question);
      setAnswer(result.answer);
    } catch (err) {
      // The backend rejects prompt-injection attempts with a 400 and a
      // generic message (MUC-2) — surfaced as-is, no special-casing here.
      setError(err.message || "Could not answer that question.");
    } finally {
      setAskLoading(false);
    }
  }

  return (
    <div style={{ background: "#f7f7f7", padding: 12, marginTop: 8, borderRadius: 4 }}>
      <button type="button" onClick={handleSummarize} disabled={summaryLoading}>
        {summaryLoading ? "Summarizing..." : "AI Summary"}
      </button>
      {summary && <p style={{ fontStyle: "italic" }}>{summary}</p>}

      <form onSubmit={handleAsk} style={{ display: "flex", gap: 4, marginTop: 8 }}>
        <input
          type="text"
          placeholder="Ask a follow-up question..."
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={500}
          style={{ flex: 1 }}
        />
        <button type="submit" disabled={askLoading}>
          {askLoading ? "Asking..." : "Ask"}
        </button>
      </form>
      {answer && <p style={{ whiteSpace: "pre-wrap" }}>{answer}</p>}
      {error && <p style={{ color: "crimson" }}>{error}</p>}
    </div>
  );
}
