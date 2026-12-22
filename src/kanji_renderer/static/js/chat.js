// Chat below the render: message list, composer with image attachments, streamed answers.

import { sendMessage } from "./api.js";
import { el, showError } from "./dom.js";
import { pastedImages, pickFiles, setupDropTarget } from "./upload.js";

const MAX_ATTACHMENTS = 4;
const $ = (id) => document.getElementById(id);

let attachments = [];  // [{file, url}]
let busy = false;

function messageNode(message) {
  const images = message.images?.length
    ? el("div", { className: "message-images" },
      message.images.map((src) => el("img", { attrs: { src, alt: "Attached image" } })))
    : null;
  return el("div", { className: `message ${message.role}` }, [images, message.content || null]);
}

function scrollToEnd() {
  const list = $("chat-messages");
  list.scrollTop = list.scrollHeight;
}

/** Draw the full history of a project. */
export function drawMessages(messages) {
  const list = $("chat-messages");
  if (messages.length === 0) {
    list.replaceChildren(el("p", { className: "chat-empty", text: "Ask a question about the image." }));
  } else {
    list.replaceChildren(...messages.map(messageNode));
  }
  scrollToEnd();
}

function drawAttachments() {
  $("chat-attachments").replaceChildren(...attachments.map((item, index) => el("div", { className: "attachment" }, [
    el("img", { attrs: { src: item.url, alt: item.file.name } }),
    el("button", { text: "x", attrs: { type: "button", "aria-label": "Remove image" },
      on: { click: () => removeAttachment(index) } }),
  ])));
}

function removeAttachment(index) {
  URL.revokeObjectURL(attachments[index].url);
  attachments.splice(index, 1);
  drawAttachments();
}

function addAttachments(files) {
  if (files.length === 0) {
    showError("Only PNG, JPEG or WebP images can be attached.");
    return;
  }
  const free = MAX_ATTACHMENTS - attachments.length;
  if (files.length > free) showError(`At most ${MAX_ATTACHMENTS} images per message.`);
  for (const file of files.slice(0, Math.max(0, free))) attachments.push({ file, url: URL.createObjectURL(file) });
  drawAttachments();
}

/** Remove pending attachments and text (when switching projects). */
export function resetComposer() {
  attachments.forEach((item) => URL.revokeObjectURL(item.url));
  attachments = [];
  drawAttachments();
  $("chat-input").value = "";
}

async function submit(getProjectId, onProjectUpdated) {
  const projectId = getProjectId();
  const content = $("chat-input").value.trim();
  if (busy || projectId === null || (!content && attachments.length === 0)) return;
  busy = true;
  $("chat-send").disabled = true;
  const files = attachments.map((item) => item.file);
  const list = $("chat-messages");
  let answer = null;
  const stillHere = () => getProjectId() === projectId;
  try {
    await sendMessage(projectId, content, files, (event) => {
      if (!stillHere()) return;
      if (event.type === "user") {
        resetComposer();
        list.querySelector(".chat-empty")?.remove();
        list.append(messageNode(event.message));
        answer = messageNode({ role: "assistant", content: "" });
        list.append(answer);
      } else if (event.type === "delta" && answer) {
        answer.append(event.text);
      } else if (event.type === "done") {
        answer?.replaceWith(messageNode(event.message));
        onProjectUpdated(event.project);
      } else if (event.type === "error") {
        answer?.remove();
        list.append(el("div", { className: "message error", text: event.message }));
      }
      scrollToEnd();
    });
  } catch (error) {
    showError(error.message);
  } finally {
    busy = false;
    $("chat-send").disabled = false;
  }
}

/**
 * Wire up the composer.
 * @param {() => number|null} getProjectId - The open project.
 * @param {(project: Object) => void} onProjectUpdated - Called with the project after an answer (name may change).
 */
export function initChat(getProjectId, onProjectUpdated) {
  const input = $("chat-input");
  $("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submit(getProjectId, onProjectUpdated);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submit(getProjectId, onProjectUpdated);
    }
  });
  input.addEventListener("paste", (event) => {
    const files = pastedImages(event);
    event.stopPropagation();  // images pasted here are chat attachments, not a new render
    if (files.length > 0) {
      event.preventDefault();
      addAttachments(files);
    }
  });
  $("chat-attach").addEventListener("click", () => pickFiles($("file-chat"), addAttachments));
  setupDropTarget(document.querySelector(".chat"), addAttachments);
}
