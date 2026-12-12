let session = null;

export const safeOrigin = window.isSecureContext;
export const getSession = () => session;
export function setSession(value) { session = value; }

export async function api(path, options = {}) {
  const headers = new Headers(options.headers);
  const body = options.body;
  if (body && !(body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, {
    method: options.method || "GET", headers,
    credentials: "same-origin",
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    cache: "no-store", signal: options.signal,
  });
  let reply;
  try { reply = await response.json(); } catch { throw new Error("接口暂不可用，请稍后再试。"); }
  if (!response.ok) {
    if (response.status === 401) setSession(null);
    throw new Error(typeof reply.message === "string" ? reply.message : "操作未完成，请核对输入。");
  }
  return reply.data;
}

export async function restoreSession() {
  if (!safeOrigin) return;
  try { setSession(await api("/auth/session")); }
  catch { setSession(null); }
}

export const send = (path, body, method = "POST") => api(path, { body, method });
export const items = async path => (await api(path)).items;

export async function upload(purpose, file) {
  const data = new FormData();
  data.append("file", file);
  return (await send(`/files/${purpose}`, data)).key;
}
