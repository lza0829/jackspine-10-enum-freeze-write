export async function get(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

function 解错(t, data, r) {
  const detail = data && data.detail;
  if (detail && typeof detail === "object") {
    // 冻写错码响应：{ detail: { 错码, 消息, 冻票号 } }
    return detail.消息 || detail.错码 || JSON.stringify(detail);
  }
  const msg = detail || t || r.statusText;
  return typeof msg === "string" ? msg : JSON.stringify(msg);
}

export async function post(path, body = {}) {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const t = await r.text();
  let data = null;
  try {
    data = t ? JSON.parse(t) : null;
  } catch {
    data = t;
  }
  if (!r.ok) {
    throw new Error(解错(t, data, r));
  }
  return data;
}
