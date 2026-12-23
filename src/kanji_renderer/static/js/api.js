// JSON API client. Every function throws an Error with a user-readable message on failure.

import { downscale } from "./downscale.js";

async function request(method, url, body) {
  const options = { method, headers: {} };
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(await errorMessage(response));
  return response.status === 204 ? null : response;
}

async function errorMessage(response) {
  try {
    const data = await response.json();
    return data.error || `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

export async function listAnalyses() {
  return (await (await request("GET", "/api/analyses")).json()).analyses;
}

export async function createAnalysis() {
  return (await request("POST", "/api/analyses")).json();
}

export async function getAnalysis(id) {
  return (await request("GET", `/api/analyses/${id}`)).json();
}

export async function renameAnalysis(id, name) {
  return (await (await request("PATCH", `/api/analyses/${id}`, { name })).json()).analysis;
}

export async function deleteAnalysis(id) {
  await request("DELETE", `/api/analyses/${id}`);
}

export async function uploadRender(id, file) {
  const form = new FormData();
  form.append("image", await downscale(file));
  return (await request("POST", `/api/analyses/${id}/render`, form)).json();
}

/**
 * Send a chat message and call onEvent for every NDJSON event of the streamed answer.
 * @param {number} id - Analysis id.
 * @param {string} content - Message text.
 * @param {File[]} files - Image attachments.
 * @param {(event: Object) => void} onEvent
 */
export async function sendMessage(id, content, files, onEvent) {
  const form = new FormData();
  form.append("content", content);
  for (const file of files) form.append("images", await downscale(file));
  const response = await request("POST", `/api/analyses/${id}/messages`, form);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (line.trim()) onEvent(JSON.parse(line));
    }
  }
  if (buffer.trim()) onEvent(JSON.parse(buffer));
}
