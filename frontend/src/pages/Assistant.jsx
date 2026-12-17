import { useCallback, useEffect, useState } from "react";
import { ChatDots, Plus, Send } from "react-bootstrap-icons";
import api from "../services/api";

const suggestedQuestions = [
  "Which devices consume the most energy?",
  "Why did our energy consumption increase?",
  "What can we do to reduce carbon emissions?",
  "Which recommendations should we prioritize?",
];

export default function Assistant() {
  const [history, setHistory] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [message, setMessage] = useState("");
  const [region, setRegion] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const loadHistory = useCallback(async () => {
    try {
      const { data } = await api.get("/assistant/conversations");
      setHistory(data.conversations);
      setError("");
    } catch {
      setError("Assistant conversation history could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/assistant/conversations")
      .then(({ data }) => {
        if (active) {
          setHistory(data.conversations);
          setError("");
        }
      })
      .catch(() => {
        if (active) setError("Assistant conversation history could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function openConversation(id) {
    try {
      const { data } = await api.get(`/assistant/conversations/${id}`);
      setConversationId(id);
      setMessages(data.messages || []);
      setError("");
    } catch {
      setError("That conversation could not be opened.");
    }
  }

  async function send(event) {
    event.preventDefault();
    if (!message.trim() || sending) return;
    const text = message.trim();
    setMessage("");
    setSending(true);
    setError("");
    setMessages((items) => [...items, { role: "user", content: text }]);
    try {
      const { data } = await api.post("/assistant/chat", {
        message: text,
        conversation_id: conversationId,
        ...(region.trim() ? { region: region.trim() } : {}),
      });
      setConversationId(data.conversation_id);
      setMessages((items) => [...items, {
        role: "assistant", content: data.answer, sources: data.sources, provider: data.provider,
      }]);
      await loadHistory();
    } catch (requestError) {
      setMessages((items) => items.slice(0, -1));
      setMessage(text);
      setError(requestError.response?.data?.detail || "The assistant could not answer this question.");
    } finally {
      setSending(false);
    }
  }

  function newConversation() {
    setConversationId(null);
    setMessages([]);
    setError("");
  }

  return (
    <div className="workspace-page">
      <div className="page-intro"><div><span className="eyebrow">Grounded assistance</span><h2>CarbonTrace AI Assistant</h2><p>Answers use organization-scoped records and identify source APIs. Utilization is not treated as energy, and no unsupported savings are claimed.</p></div><button className="secondary-button" onClick={newConversation}><Plus /> New conversation</button></div>
      <div className="notice warning">Gemini is used only for questions that cannot be answered directly from organization data, and only when an administrator configures a server-side key and explicitly enables data sharing. Enabling sharing sends this current question and relevant recent conversation history, together with aggregate organization facts, to Google Gemini. Do not enter passwords or unrelated confidential information.</div>
      {error && <div className="notice error" role="alert">{error}</div>}
      <section className="assistant-layout">
        <aside className="panel conversation-list"><div className="panel-header"><div><span className="eyebrow">Saved</span><h3>Conversations</h3></div></div>{loading ? <p className="muted-copy">Loading...</p> : history.length === 0 ? <p className="empty-copy">No saved conversations.</p> : history.map((item) => <button key={item.conversation_id} className={`conversation-link ${conversationId === item.conversation_id ? "selected" : ""}`} onClick={() => openConversation(item.conversation_id)}>{item.title}<small>{item.message_count} messages</small></button>)}</aside>
        <section className="panel assistant-chat" aria-label="Assistant chat">
          <div className="chat-messages" aria-live="polite">
            {messages.length === 0 ? (
              <div className="chat-empty">
                <ChatDots aria-hidden="true" />
                <h3>Ask about your organization's data</h3>
                <p>Answers use organization records when available and show their sources. Try a question:</p>
                <div className="assistant-suggestions">
                  {suggestedQuestions.map((question) => (
                    <button
                      className="assistant-suggestion"
                      key={question}
                      type="button"
                      onClick={() => setMessage(question)}
                      disabled={sending}
                    >
                      {question}
                    </button>
                  ))}
                </div>
              </div>
            ) : messages.map((item, index) => (
              <article
                key={`${item.created_at || "pending"}-${index}`}
                className={`chat-message ${item.role === "user" ? "user-message" : ""}`}
              >
                <strong>{item.role === "user" ? "You" : "CarbonTrace AI"}</strong>
                <p>{item.content}</p>
                {item.provider && (
                  <small>
                    {item.provider === "gemini"
                      ? "Gemini response, grounded in aggregate organization data"
                      : "Answered from organization data"}
                  </small>
                )}
                {item.sources?.length > 0 && (
                  <div className="chat-sources">
                    <span>Sources</span>
                    {item.sources.map((source) => <code key={source}>{source}</code>)}
                  </div>
                )}
              </article>
            ))}
          </div>
          <form className="chat-form" onSubmit={send}><label className="form-field">Carbon reporting region (optional)<input value={region} onChange={(event) => setRegion(event.target.value)} maxLength={80} placeholder="e.g. US-CA" /></label><div className="chat-input-row"><textarea value={message} onChange={(event) => setMessage(event.target.value)} maxLength={4000} rows={2} placeholder="Ask a question about your data..." aria-label="Message" /><button className="primary-button" type="submit" disabled={sending || !message.trim()}><Send /> {sending ? "Thinking..." : "Send"}</button></div></form>
        </section>
      </section>
    </div>
  );
}
