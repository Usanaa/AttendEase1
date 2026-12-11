/**
 * Lightweight fetch wrapper for AttendEase Flask REST APIs.
 */
window.AttendEaseAPI = {
  async request(url, options = {}) {
    const config = {
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    };

    const response = await fetch(url, config);
    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json")
      ? await response.json()
      : { error: await response.text() };

    if (!response.ok) {
      const error = new Error(payload.error || "Request failed");
      error.status = response.status;
      error.payload = payload;
      throw error;
    }
    return payload;
  },

  get(url) {
    return this.request(url, { method: "GET" });
  },

  post(url, body) {
    return this.request(url, {
      method: "POST",
      body: JSON.stringify(body || {}),
    });
  },

  put(url, body) {
    return this.request(url, {
      method: "PUT",
      body: JSON.stringify(body || {}),
    });
  },

  delete(url) {
    return this.request(url, { method: "DELETE" });
  },
};
