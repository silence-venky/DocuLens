const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export function getToken() {
  return localStorage.getItem("doculens_token");
}

export function setToken(token) {
  localStorage.setItem("doculens_token", token);
}

export function clearToken() {
  localStorage.removeItem("doculens_token");
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };

  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      message = errData.detail || message;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(message);
  }

  if (res.status === 204) return null;
  return res.json();
}

export const authApi = {
  login: (email, password) =>
    request("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (full_name, email, password) =>
    request("/auth/register", {
      method: "POST",
      body: JSON.stringify({ full_name, email, password }),
    }),
  me: () => request("/auth/me"),
};

export const docsApi = {
  list: () => request("/documents"),
  upload: (file, title) => {
    const formData = new FormData();
    formData.append("file", file);
    if (title && title.trim()) {
      formData.append("title", title.trim());
    }
    return request("/documents/upload", {
      method: "POST",
      body: formData,
    });
  },
  remove: (docId) =>
    request(`/documents/${docId}`, {
      method: "DELETE",
    }),
};

export const chatApi = {
  ask: ({ question, session_id = null, document_id = null, top_k = 4 }) =>
    request("/chat/ask", {
      method: "POST",
      body: JSON.stringify({ question, session_id, document_id, top_k }),
    }),
  sessions: () => request("/chat/sessions"),
  messages: (sessionId) => request(`/chat/sessions/${sessionId}/messages`),
  deleteSession: (sessionId) =>
    request(`/chat/sessions/${sessionId}`, {
      method: "DELETE",
    }),
};