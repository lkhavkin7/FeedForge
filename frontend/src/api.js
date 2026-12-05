const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `Request failed with status ${status}`);
    this.status = status;
  }
}

// credentials: "include" on every call — the session is an httpOnly cookie
// (Section 6 decision), so the browser must be told to send/accept it
// across the frontend/backend origin split.
async function request(path, options = {}) {
  const resp = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    headers: options.body ? { "Content-Type": "application/json" } : undefined,
    ...options,
  });

  if (resp.status === 204) return null;

  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    throw new ApiError(resp.status, data?.detail);
  }
  return data;
}

export const api = {
  register: (email, password) =>
    request("/register", { method: "POST", body: JSON.stringify({ email, password }) }),

  login: (email, password) =>
    request("/login", { method: "POST", body: JSON.stringify({ email, password }) }),

  logout: () => request("/logout", { method: "POST" }),

  getArticles: (sector, q) => {
    const params = new URLSearchParams();
    if (sector) params.set("sector", sector);
    if (q) params.set("q", q);
    const qs = params.toString();
    return request(`/dashboard/articles${qs ? `?${qs}` : ""}`);
  },

  refresh: () => request("/dashboard/refresh", { method: "POST" }),

  summarize: (articleId) =>
    request("/assistant/summarize", { method: "POST", body: JSON.stringify({ article_id: articleId }) }),

  ask: (articleId, question) =>
    request("/assistant/ask", { method: "POST", body: JSON.stringify({ article_id: articleId, question }) }),

  getProfile: () => request("/account/me"),

  updatePreferences: (sectors, deliveryMethod) =>
    request("/account/preferences", {
      method: "PATCH",
      body: JSON.stringify({ sectors, delivery_method: deliveryMethod }),
    }),

  changePassword: (currentPassword, newPassword) =>
    request("/account/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),

  changeEmail: (currentPassword, newEmail) =>
    request("/account/change-email", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_email: newEmail }),
    }),

  getAuditLog: (filters = {}) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value) params.set(key, value);
    }
    const qs = params.toString();
    return request(`/admin/audit-log${qs ? `?${qs}` : ""}`);
  },

  listUsers: (emailFilter) => {
    const params = new URLSearchParams();
    if (emailFilter) params.set("email", emailFilter);
    const qs = params.toString();
    return request(`/admin/users${qs ? `?${qs}` : ""}`);
  },

  deactivateUser: (userId) => request(`/admin/users/${userId}/deactivate`, { method: "POST" }),

  forceUnlockUser: (userId) => request(`/admin/users/${userId}/force-unlock`, { method: "POST" }),
};

export { ApiError };
