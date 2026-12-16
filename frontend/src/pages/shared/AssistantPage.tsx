/**
 * Assistant page (W-23) — RAG chat with cited sources panel.
 *
 * M14: answers come from the company KB with [1][2] citations.
 * Unsafe requests are refused pre-LLM by the backend.
 */

import { useState, useRef, useEffect } from "react";
import { Link } from "react-router-dom";
import api from "../../lib/api";

interface Citation {
  index: number;
  source: string;
  document_type: string;
  similarity: number;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  refused?: boolean;
}

export default function AssistantPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content:
        "Hello! I'm your security awareness assistant. Ask me about phishing, passwords, reporting procedures, or your organisation's security policies. I answer only from your organisation's knowledge base, with citations.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendMessage() {
    const question = input.trim();
    if (!question || loading) return;

    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setLoading(true);

    try {
      const response = await api.post<{
        answer: string;
        citations: Citation[];
        refused: boolean;
        sources_used: number;
      }>("/assistant/chat", { question });

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: response.data.answer,
          citations: response.data.citations,
          refused: response.data.refused,
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Sorry, I couldn't reach the assistant. Please try again.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col">
      {/* Header */}
      <div className="border-b border-[var(--border)] px-6 py-4">
        <h1 className="text-2xl font-semibold text-navy">
          Security Assistant
        </h1>
        <p className="text-sm text-[var(--muted-foreground)]">
          AI-powered answers from your organisation's knowledge base — with citations
        </p>
        {/* N-5 local-processing disclosure */}
        <span className="mt-2 inline-flex items-center gap-1 rounded-full border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-xs text-[var(--muted-foreground)]">
          <span className="material-symbols-outlined text-[14px]">public</span>
          Processed on this deployment's local model
        </span>
      </div>

      {/* Chat area */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        <div className="mx-auto max-w-3xl space-y-4">
          {messages.map((msg, i) => (
            <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[80%] rounded-lg px-4 py-3 text-sm ${
                  msg.role === "user"
                    ? "bg-[var(--accent)] text-[var(--accent-foreground)]"
                    : msg.refused
                      ? "border border-red-200 bg-red-50 text-red-900"
                      : "bg-[var(--card)] text-[var(--foreground)] border border-[var(--border)]"
                }`}
              >
                <p className="whitespace-pre-wrap">{msg.content}</p>

                {/* Citations panel */}
                {msg.citations && msg.citations.length > 0 && (
                  <div className="mt-3 border-t border-[var(--border)] pt-2">
                    <p className="mb-1 text-xs font-medium text-[var(--muted-foreground)]">
                      Sources:
                    </p>
                    <ul className="space-y-1">
                      {msg.citations.map((c) => (
                        <li key={c.index} className="text-xs text-[var(--muted-foreground)]">
                          [{c.index}] {c.source}{" "}
                          <span className="italic">({c.document_type})</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Spec 1.2a reachability: the assistant offers the journey on its
                    answers (not on refusals — those are out-of-scope, not a threat). */}
                {msg.role === "assistant" && !msg.refused && (
                  <div className="mt-3 border-t border-[var(--border)] pt-2">
                    <Link
                      to="/my/journey"
                      className="text-xs font-medium text-[var(--accent)] underline"
                    >
                      Got something suspicious? Start a Resilience Journey →
                    </Link>
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] px-4 py-3 text-sm text-[var(--muted-foreground)]">
                Thinking…
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      {/* Input area */}
      <div className="border-t border-[var(--border)] px-6 py-4">
        <div className="mx-auto flex max-w-3xl gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && void sendMessage()}
            placeholder="Ask about phishing, passwords, security policies…"
            disabled={loading}
            className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--card)] px-4 py-2 text-sm text-[var(--foreground)] placeholder:text-[var(--muted-foreground)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]"
          />
          <button
            onClick={() => void sendMessage()}
            disabled={loading || !input.trim()}
            className="rounded-lg bg-[var(--accent)] px-6 py-2 text-sm font-medium text-[var(--accent-foreground)] disabled:opacity-50"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  );
}