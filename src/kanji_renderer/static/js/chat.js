// Chat below the render: message list, composer with image attachments, streamed answers.

import { sendMessage } from "./api.js";
import { isNarrow, isTouch } from "./device.js";
import { el, showError } from "./dom.js";
import { icon } from "./icons.js";
import { chooseImages } from "./image-source.js";
import { pastedImages, setupDropTarget } from "./upload.js";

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

/** Keep a streamed answer in view. In the phone layout the whole page scrolls instead of the message list. */
function followAnswer() {
  const main = document.querySelector(".main");
  if (isNarrow()) main.scrollTop = main.scrollHeight;
  else scrollToEnd();
}

/** Draw the full history of an analysis. */
export function drawMessages(messages) {
  $("chat-messages").replaceChildren(...messages.map(messageNode));
  scrollToEnd();
}

function drawAttachments() {
  $("chat-attachments").replaceChildren(...attachments.map((item, index) => el("div", { className: "attachment" }, [
    el("img", { attrs: { src: item.url, alt: item.file.name } }),
    el("button", { attrs: { type: "button", title: "Remove image", "aria-label": "Remove image" },
      on: { click: () => removeAttachment(index) } }, [icon("close")]),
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

/** Remove pending attachments and text (when switching analyses). */
export function resetComposer() {
  attachments.forEach((item) => URL.revokeObjectURL(item.url));
  attachments = [];
  drawAttachments();
  $("chat-input").value = "";
}

async function submit(getAnalysisId, onAnalysisUpdated) {
  const analysisId = getAnalysisId();
  const content = $("chat-input").value.trim();
  if (busy || analysisId === null || (!content && attachments.length === 0)) return;
  busy = true;
  $("chat-send").disabled = true;
  const files = attachments.map((item) => item.file);
  const list = $("chat-messages");
  let answer = null;
  const stillHere = () => getAnalysisId() === analysisId;
  try {
    await sendMessage(analysisId, content, files, (event) => {
      if (!stillHere()) return;
      if (event.type === "user") {
        resetComposer();
        list.append(messageNode(event.message));
        answer = messageNode({ role: "assistant", content: "" });
        list.append(answer);
      } else if (event.type === "delta" && answer) {
        answer.append(event.text);
      } else if (event.type === "done") {
        answer?.replaceWith(messageNode(event.message));
        onAnalysisUpdated(event.analysis);
      } else if (event.type === "error") {
        answer?.remove();
        list.append(el("div", { className: "message error", text: event.message }));
      }
      followAnswer();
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
 * @param {() => number|null} getAnalysisId - The open analysis.
 * @param {(analysis: Object) => void} onAnalysisUpdated - Called with the analysis after an answer (name may change).
 */
export function initChat(getAnalysisId, onAnalysisUpdated) {
  const input = $("chat-input");
  $("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submit(getAnalysisId, onAnalysisUpdated);
  });
  if (isTouch()) input.placeholder = "Ask in English or Japanese";
  input.addEventListener("keydown", (event) => {
    if (isTouch()) return;  // on-screen keyboard: Enter writes a new line, the button sends
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submit(getAnalysisId, onAnalysisUpdated);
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
  $("chat-attach").addEventListener("click", () => chooseImages($("file-chat"), addAttachments));
  setupDropTarget(document.querySelector(".chat"), addAttachments);
}
