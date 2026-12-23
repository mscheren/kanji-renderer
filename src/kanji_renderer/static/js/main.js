// App wiring: state, routing (#/analyses/<id>), global paste and drop, render upload.

import * as api from "./api.js";
import { initBack } from "./back.js";
import { drawMessages, initChat, resetComposer } from "./chat.js";
import { inlineEdit, showError } from "./dom.js";
import { closeDrawer, initDrawer } from "./drawer.js";
import { fillIcons } from "./icons.js";
import { chooseImages, sourceButtons, takePhoto } from "./image-source.js";
import { drawLoading, drawRender } from "./render.js";
import { initSidebarResize } from "./resize.js";
import { initSheet } from "./sheet.js";
import { drawSidebar } from "./sidebar.js";
import { pastedImages, pickFiles, setupDropTarget } from "./upload.js";

const $ = (id) => document.getElementById(id);
const state = { analyses: [], current: null };  // current: {analysis, render, messages}
let uploading = false;

const renderHandlers = {
  onSelect: () => pickFiles($("file-render"), uploadRender),
  onCamera: () => takePhoto(uploadRender),
  onReplace: () => chooseImages($("file-render"), uploadRender),
};

const currentId = () => state.current?.analysis.id ?? null;

function redrawSidebar() {
  drawSidebar(state.analyses, currentId(), {
    onOpen: (id) => { closeDrawer(); location.hash = `#/analyses/${id}`; },
    onRename: rename,
    onDelete: remove,
  });
}

function redrawAnalysis() {
  const open = state.current !== null;
  $("empty-state").hidden = open;
  $("analysis-view").hidden = !open;
  if (!open) return;
  $("analysis-title").textContent = state.current.analysis.name;
  document.title = `${state.current.analysis.name} - Kanji Renderer`;
  drawRender($("render-area"), state.current.render, renderHandlers);
  drawMessages(state.current.messages);
}

/** Replace an analysis in the sidebar list (after rename or name inference). */
function updateAnalysis(analysis) {
  state.analyses = state.analyses.map((item) => (item.id === analysis.id ? analysis : item));
  if (state.current?.analysis.id === analysis.id) {
    state.current.analysis = analysis;
    $("analysis-title").textContent = analysis.name;
    document.title = `${analysis.name} - Kanji Renderer`;
  }
  redrawSidebar();
}

async function refreshList() {
  state.analyses = await api.listAnalyses();
  redrawSidebar();
}

async function openFromHash() {
  const match = location.hash.match(/^#\/analyses\/(\d+)$/);
  const id = match ? Number(match[1]) : null;
  if (id !== null && id === currentId()) {  // already loaded (e.g. analysis just created by an upload)
    redrawSidebar();
    return;
  }
  resetComposer();
  if (id === null) {
    state.current = null;
  } else {
    try {
      state.current = await api.getAnalysis(id);
    } catch (error) {
      showError(error.message);
      state.current = null;
      history.replaceState(null, "", location.pathname);
    }
  }
  redrawAnalysis();
  redrawSidebar();
}

async function createAndOpen() {
  const data = await api.createAnalysis();
  state.analyses.unshift(data.analysis);
  location.hash = `#/analyses/${data.analysis.id}`;
  return data;
}

async function rename(id, name) {
  try {
    updateAnalysis(await api.renameAnalysis(id, name));
  } catch (error) {
    showError(error.message);
  }
}

async function remove(analysis) {
  if (!confirm(`Delete the analysis "${analysis.name}" with its image and chat?`)) return;
  try {
    await api.deleteAnalysis(analysis.id);
    state.analyses = state.analyses.filter((item) => item.id !== analysis.id);
    if (currentId() === analysis.id) location.hash = "";
    redrawSidebar();
  } catch (error) {
    showError(error.message);
  }
}

/** Recognize an image as the render of the open analysis (or of a new analysis if none is open). */
async function uploadRender(files) {
  if (files.length === 0) {
    showError("Please use a PNG, JPEG or WebP image.");
    return;
  }
  if (uploading) return;
  if (state.current?.render && !confirm("Replace the current image? Each analysis holds exactly one render.")) return;
  uploading = true;
  try {
    if (state.current === null) {
      state.current = await createAndOpen();
      redrawAnalysis();
    }
    const analysisId = currentId();
    drawLoading($("render-area"));
    const data = await api.uploadRender(analysisId, files[0]);
    if (currentId() === analysisId) {
      state.current = data;
      redrawAnalysis();
    }
    updateAnalysis(data.analysis);
  } catch (error) {
    showError(error.message);
    if (state.current) drawRender($("render-area"), state.current.render, renderHandlers);
  } finally {
    uploading = false;
  }
}

function init() {
  fillIcons();
  $("new-analysis").addEventListener("click", () => {
    closeDrawer();
    createAndOpen().catch((error) => showError(error.message));
  });
  const renameCurrent = async () => {
    const value = await inlineEdit($("analysis-title"), state.current.analysis.name);
    if (value && value !== state.current.analysis.name) rename(currentId(), value);
  };
  $("rename-analysis").addEventListener("click", renameCurrent);
  $("analysis-title").addEventListener("dblclick", renameCurrent);
  $("empty-dropzone").addEventListener("click", renderHandlers.onSelect);
  $("empty-dropzone").addEventListener("keydown", (event) => {
    if (event.key === "Enter") renderHandlers.onSelect();
  });
  $("empty-sources").append(sourceButtons(renderHandlers));
  setupDropTarget($("empty-dropzone"), uploadRender);
  setupDropTarget($("render-area"), uploadRender);
  // Paste outside the chat input: the image becomes the render (the chat input stops its own paste events)
  document.addEventListener("paste", (event) => {
    const files = pastedImages(event);
    if (files.length > 0 && event.target.tagName !== "INPUT") {
      event.preventDefault();
      uploadRender(files);
    }
  });
  // Dropping outside a drop target must not open the image in the browser tab
  window.addEventListener("dragover", (event) => event.preventDefault());
  window.addEventListener("drop", (event) => event.preventDefault());
  window.addEventListener("hashchange", openFromHash);
  initChat(currentId, updateAnalysis);
  initSidebarResize();
  initDrawer();
  initSheet();
  initBack();
  refreshList().then(openFromHash).catch((error) => showError(error.message));
}

init();
