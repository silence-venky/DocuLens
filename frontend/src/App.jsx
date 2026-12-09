import { useEffect, useState } from "react";
import { authApi, chatApi, clearToken, docsApi, getToken, setToken } from "./api";
import "./index.css";

function GhostEmblem({ size = 34 }) {
  return (
    <span className="snap-ghost" style={{ width: size, height: size }} aria-hidden="true">
      <svg viewBox="0 0 64 64" width={size * 0.72} height={size * 0.72}>
        <path
          fill="#18191c"
          d="M32 8c-11.2 0-18.5 7.7-18.5 19.2 0 4.8.6 9-.9 12.7-1.4 3.4-4.5 5.4-7.1 6.4-.9.3-1.2 1.5-.6 2.2 1.7 1.9 4.5 2.9 7.8 3.3.4 2.4 1.4 4.2 3.4 4.2 2.2 0 3.9-1.4 6.2-1.4 2.6 0 4.6 1.8 10.1 1.8s7.5-1.8 10.1-1.8c2.3 0 4 1.4 6.2 1.4 2 0 3-1.8 3.4-4.2 3.3-.4 6.1-1.4 7.8-3.3.6-.7.3-1.9-.6-2.2-2.6-1-5.7-3-7.1-6.4-1.5-3.7-.9-7.9-.9-12.7C50.5 15.7 43.2 8 32 8z"
        />
        <circle cx="25.5" cy="25.5" r="2.6" fill="#fffc00" />
        <circle cx="38.5" cy="25.5" r="2.6" fill="#fffc00" />
        <path
          d="M25 33.5c2 2.4 12 2.4 14 0"
          fill="none"
          stroke="#fffc00"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
      </svg>
    </span>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [authMode, setAuthMode] = useState("login");
  const [authForm, setAuthForm] = useState({
    full_name: "",
    email: "",
    password: "",
  });
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  const [documents, setDocuments] = useState([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadTitle, setUploadTitle] = useState("");
  const [uploading, setUploading] = useState(false);

  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [bannerError, setBannerError] = useState("");

  async function loadWorkspace(preferredSessionId = null) {
    const [meData, docsData, sessionsData] = await Promise.all([
      authApi.me(),
      docsApi.list(),
      chatApi.sessions(),
    ]);
    setUser(meData);
    setDocuments(docsData);
    setSessions(sessionsData);

    const targetSessionId = preferredSessionId ?? activeSessionId;
    if (targetSessionId) {
      setActiveSessionId(targetSessionId);
      const msgs = await chatApi.messages(targetSessionId);
      setMessages(msgs);
    } else if (sessionsData.length > 0) {
      const firstId = sessionsData[0].id;
      setActiveSessionId(firstId);
      const msgs = await chatApi.messages(firstId);
      setMessages(msgs);
    }
  }

  useEffect(() => {
    if (getToken()) {
      loadWorkspace().catch(() => {
        clearToken();
        setUser(null);
      });
    }
  }, []);

  async function handleAuthSubmit(e) {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);
    try {
      const data =
        authMode === "login"
          ? await authApi.login(authForm.email, authForm.password)
          : await authApi.register(
              authForm.full_name,
              authForm.email,
              authForm.password
            );
      setToken(data.access_token);
      setUser(data.user);
      const [docsData, sessionsData] = await Promise.all([
        docsApi.list(),
        chatApi.sessions(),
      ]);
      setDocuments(docsData);
      setSessions(sessionsData);
      if (sessionsData.length > 0) {
        setActiveSessionId(sessionsData[0].id);
        setMessages(await chatApi.messages(sessionsData[0].id));
      }
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthLoading(false);
    }
  }

  function handleLogout() {
    clearToken();
    setUser(null);
    setDocuments([]);
    setSessions([]);
    setActiveSessionId(null);
    setMessages([]);
  }

  async function handleSelectSession(sessionId) {
    setActiveSessionId(sessionId);
    setBannerError("");
    try {
      const msgs = await chatApi.messages(sessionId);
      setMessages(msgs);
    } catch (err) {
      setBannerError(err.message);
    }
  }

  function handleNewChat() {
    setActiveSessionId(null);
    setMessages([]);
    setBannerError("");
  }

  async function handleUpload(e) {
    e.preventDefault();
    if (!uploadFile) return;
    setUploading(true);
    setBannerError("");
    try {
      await docsApi.upload(uploadFile, uploadTitle);
      setUploadFile(null);
      setUploadTitle("");
      const inputEl = document.getElementById("doc-file-input");
      if (inputEl) inputEl.value = "";
      setDocuments(await docsApi.list());
    } catch (err) {
      setBannerError(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteDoc(docId) {
    setBannerError("");
    try {
      await docsApi.remove(docId);
      if (String(selectedDocId) === String(docId)) {
        setSelectedDocId("");
      }
      setDocuments(await docsApi.list());
    } catch (err) {
      setBannerError(err.message);
    }
  }

  async function handleAsk(e) {
    e.preventDefault();
    if (!question.trim() || asking) return;
    const promptText = question.trim();
    setQuestion("");
    setAsking(true);
    setBannerError("");

    const optimisticUser = {
      id: `tmp-u-${Date.now()}`,
      sender: "user",
      content: promptText,
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const res = await chatApi.ask({
        question: promptText,
        session_id: activeSessionId,
        document_id: selectedDocId ? Number(selectedDocId) : null,
        top_k: 4,
      });
      setActiveSessionId(res.session_id);
      const [updatedSessions, updatedMessages] = await Promise.all([
        chatApi.sessions(),
        chatApi.messages(res.session_id),
      ]);
      setSessions(updatedSessions);
      setMessages(updatedMessages);
    } catch (err) {
      setBannerError(err.message);
    } finally {
      setAsking(false);
    }
  }

  if (!user) {
    return (
      <div className="auth-shell">
        <div className="auth-grid">
          <div className="auth-showcase">
            <div className="auth-pill">⚡ Cited RAG · FastAPI + Gemini</div>

            <div className="auth-hero-brand">
              <GhostEmblem size={54} />
              <div>
                <h1>DocuLens</h1>
                <p className="auth-tagline">
                  Snap-fast document Q&amp;A with grounded answers and page-level source receipts.
                </p>
              </div>
            </div>

            <div className="auth-features">
              <div className="auth-feature-item">
                <span className="auth-feature-icon">📌</span>
                <div>
                  <strong>Verifiable Source Receipts</strong>
                  <p>Every answer highlights the exact document, page number, and chunk used.</p>
                </div>
              </div>

              <div className="auth-feature-item">
                <span className="auth-feature-icon">📂</span>
                <div>
                  <strong>Instant PDF, TXT &amp; Markdown Indexing</strong>
                  <p>Upload files once and query across your full library or filter to a single doc.</p>
                </div>
              </div>

              <div className="auth-feature-item">
                <span className="auth-feature-icon">💬</span>
                <div>
                  <strong>Persistent Chat Streaks</strong>
                  <p>Resume previous research threads anytime with live latency telemetry.</p>
                </div>
              </div>
            </div>
          </div>

          <div className="auth-card">
            <div className="auth-card-top">
              <h2>{authMode === "login" ? "Welcome back" : "Create account"}</h2>
              <GhostEmblem size={38} />
            </div>
            <p className="muted small">
              {authMode === "login"
                ? "Sign in to open your indexed docs and chat history."
                : "Register in seconds to start uploading and asking questions."}
            </p>

            <div className="tabs">
              <button
                type="button"
                className={authMode === "login" ? "active" : ""}
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                }}
              >
                Sign In
              </button>
              <button
                type="button"
                className={authMode === "register" ? "active" : ""}
                onClick={() => {
                  setAuthMode("register");
                  setAuthError("");
                }}
              >
                Register
              </button>
            </div>

            <form onSubmit={handleAuthSubmit} className="stack">
              {authMode === "register" && (
                <label className="field-label">
                  Full Name
                  <input
                    type="text"
                    placeholder="Enter your full name"
                    value={authForm.full_name}
                    onChange={(e) =>
                      setAuthForm({ ...authForm, full_name: e.target.value })
                    }
                    required
                  />
                </label>
              )}
              <label className="field-label">
                Email Address
                <input
                  type="email"
                  placeholder="you@example.com"
                  value={authForm.email}
                  onChange={(e) =>
                    setAuthForm({ ...authForm, email: e.target.value })
                  }
                  required
                />
              </label>
              <label className="field-label">
                Password
                <input
                  type="password"
                  placeholder="Min 6 characters"
                  value={authForm.password}
                  onChange={(e) =>
                    setAuthForm({ ...authForm, password: e.target.value })
                  }
                  required
                />
              </label>
              {authError && <div className="error-box">{authError}</div>}
              <button type="submit" className="primary-btn auth-submit" disabled={authLoading}>
                {authLoading
                  ? "Connecting to server..."
                  : authMode === "login"
                  ? "Sign In ⚡"
                  : "Create Account ✨"}
              </button>
            </form>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <div className="brand-left">
            <GhostEmblem size={34} />
            <h2>DocuLens</h2>
            <span className="badge">{user.role}</span>
          </div>
          <button type="button" className="ghost-btn" onClick={handleLogout}>
            Logout
          </button>
        </div>

        <div className="user-pill">
          <span className="online-dot" />
          <span className="small">{user.email}</span>
        </div>

        <div className="section">
          <div className="section-header">
            <h3>📂 Doc Drops</h3>
            <span className="count-pill">{documents.length}</span>
          </div>

          <form onSubmit={handleUpload} className="stack compact">
            <input
              id="doc-file-input"
              type="file"
              accept=".pdf,.txt,.md"
              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
              required
            />
            <input
              type="text"
              placeholder="Optional snap title"
              value={uploadTitle}
              onChange={(e) => setUploadTitle(e.target.value)}
            />
            <button
              type="submit"
              className="primary-btn"
              disabled={uploading || !uploadFile}
            >
              {uploading ? "Indexing chunks..." : "Upload & Index ⚡"}
            </button>
          </form>

          <div className="doc-list">
            {documents.map((doc) => (
              <div key={doc.id} className="doc-item">
                <div>
                  <div className="doc-title">📎 {doc.title}</div>
                  <div className="muted small">
                    {doc.file_type.toUpperCase()} · {doc.chunk_count} chunks ·{" "}
                    <span className="status-tag">{doc.status}</span>
                  </div>
                </div>
                {user.role === "admin" && (
                  <button
                    type="button"
                    className="danger-btn"
                    onClick={() => handleDeleteDoc(doc.id)}
                    title="Delete document"
                  >
                    ×
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="section">
          <div className="section-header">
            <h3>💬 Chat Streaks</h3>
            <button type="button" className="ghost-btn" onClick={handleNewChat}>
              + New
            </button>
          </div>
          <div className="session-list">
            {sessions.map((s) => (
              <button
                key={s.id}
                type="button"
                className={`session-item ${
                  activeSessionId === s.id ? "active" : ""
                }`}
                onClick={() => handleSelectSession(s.id)}
              >
                <span>{s.title}</span>
                {activeSessionId === s.id && (
                  <span className="streak-tag">🔥</span>
                )}
              </button>
            ))}
          </div>
        </div>
      </aside>

      <main className="chat-panel">
        <header className="chat-header">
          <div className="header-title-wrap">
            <h3>Grounded Document Assistant</h3>
            <span className="deco-ribbon">✨ Cited RAG · Live Latency</span>
          </div>
          <select
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            className="doc-filter"
          >
            <option value="">🌐 All Indexed Documents</option>
            {documents
              .filter((d) => d.status === "ready")
              .map((d) => (
                <option key={d.id} value={d.id}>
                  📄 {d.title}
                </option>
              ))}
          </select>
        </header>

        {bannerError && <div className="error-box">{bannerError}</div>}

        <div className="messages">
          {messages.length === 0 && (
            <div className="empty-state">
              <div className="empty-emoji">👻⚡</div>
              <div>
                Drop a question about your uploaded docs—like skills,
                highlights, or sections in <strong>ResumeV.pdf</strong>.
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <div key={msg.id} className={`message-card ${msg.sender}`}>
              <div className="message-meta">
                <strong>
                  {msg.sender === "user" ? "You · 💙" : "DocuLens · 👻"}
                </strong>
                {msg.sender === "assistant" && msg.latency_ms != null && (
                  <span className="telemetry">⚡ {msg.latency_ms} ms</span>
                )}
              </div>
              <div className="message-body">{msg.content}</div>

              {Array.isArray(msg.citations) && msg.citations.length > 0 && (
                <div className="citations">
                  <div className="citations-label">📌 Source Receipts</div>
                  {msg.citations.map((c, idx) => (
                    <div key={idx} className="citation-chip">
                      <strong>
                        {c.doc_title} · p.{c.page_number} · chunk #{c.chunk_index}
                      </strong>
                      <p>{c.snippet}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}

          {asking && (
            <div className="message-card assistant typing-card">
              <span className="dots">
                <span>●</span>
                <span>●</span>
                <span>●</span>
              </span>
              <span className="muted small">Scanning vector chunks...</span>
            </div>
          )}
        </div>

        <form onSubmit={handleAsk} className="composer">
          <input
            type="text"
            placeholder="Send a snap question to your docs..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={asking}
          />
          <button type="submit" className="primary-btn" disabled={asking}>
            {asking ? "Sending..." : "Send ⚡"}
          </button>
        </form>
      </main>
    </div>
  );
}