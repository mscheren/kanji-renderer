// App wiring: state, routing (#/analyses/<id>), global paste and drop, render upload.
// The UI calls a project an "analysis"; the code and the API keep the name "project".

import * as api from "./api.js";
import { drawMessages, initChat, resetComposer } from "./chat.js";
import { inlineEdit, showError } from "./dom.js";
import { drawLoading, drawRender } from "./render.js";
import { initSidebarResize } from "./resize.js";
import { drawSidebar } from "./sidebar.js";
import { pastedImages, pickFiles, setupDropTarget } from "./upload.js";

const $ = (id) => document.getElementById(id);
const state = { projects: [], current: null };  // current: {project, render, messages}
let uploading = false;

const currentId = () => state.current?.project.id ?? null;

function redrawSidebar() {
  drawSidebar(state.projects, currentId(), {
    onOpen: (id) => { location.hash = `#/analyses/${id}`; },
    onRename: rename,
    onDelete: remove,
  });
}

function redrawProject() {
  const open = state.current !== null;
  $("empty-state").hidden = open;
  $("project-view").hidden = !open;
  if (!open) return;
  $("project-title").textContent = state.current.project.name;
  document.title = `${state.current.project.name} - Kanji Renderer`;
  drawRender($("render-area"), state.current.render, { onSelect: selectRenderFile });
  drawMessages(state.current.messages);
}

/** Replace a project in the sidebar list (after rename or name inference). */
function updateProject(project) {
  state.projects = state.projects.map((p) => (p.id === project.id ? project : p));
  if (state.current?.project.id === project.id) {
    state.current.project = project;
    $("project-title").textContent = project.name;
    document.title = `${project.name} - Kanji Renderer`;
  }
  redrawSidebar();
}

async function refreshList() {
  state.projects = await api.listProjects();
  redrawSidebar();
}

async function openFromHash() {
  const match = location.hash.match(/^#\/analyses\/(\d+)$/);
  const id = match ? Number(match[1]) : null;
  if (id !== null && id === currentId()) {  // already loaded (e.g. project just created by an upload)
    redrawSidebar();
    return;
  }
  resetComposer();
  if (id === null) {
    state.current = null;
  } else {
    try {
      state.current = await api.getProject(id);
    } catch (error) {
      showError(error.message);
      state.current = null;
      history.replaceState(null, "", location.pathname);
    }
  }
  redrawProject();
  redrawSidebar();
}

async function createAndOpen() {
  const data = await api.createProject();
  state.projects.unshift(data.project);
  location.hash = `#/analyses/${data.project.id}`;
  return data;
}

async function rename(id, name) {
  try {
    updateProject(await api.renameProject(id, name));
  } catch (error) {
    showError(error.message);
  }
}

async function remove(project) {
  if (!confirm(`Delete the analysis "${project.name}" with its image and chat?`)) return;
  try {
    await api.deleteProject(project.id);
    state.projects = state.projects.filter((p) => p.id !== project.id);
    if (currentId() === project.id) location.hash = "";
    redrawSidebar();
  } catch (error) {
    showError(error.message);
  }
}

/** Analyse an image as the render of the open project (or of a new project if none is open). */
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
      redrawProject();
    }
    const projectId = currentId();
    drawLoading($("render-area"));
    const data = await api.uploadRender(projectId, files[0]);
    if (currentId() === projectId) {
      state.current = data;
      redrawProject();
    }
    updateProject(data.project);
  } catch (error) {
    showError(error.message);
    if (state.current) drawRender($("render-area"), state.current.render, { onSelect: selectRenderFile });
  } finally {
    uploading = false;
  }
}

function selectRenderFile() {
  pickFiles($("file-render"), uploadRender);
}

function init() {
  $("new-project").addEventListener("click", () => createAndOpen().catch((error) => showError(error.message)));
  const renameCurrent = async () => {
    const value = await inlineEdit($("project-title"), state.current.project.name);
    if (value && value !== state.current.project.name) rename(currentId(), value);
  };
  $("rename-project").addEventListener("click", renameCurrent);
  $("project-title").addEventListener("dblclick", renameCurrent);
  $("empty-dropzone").addEventListener("click", selectRenderFile);
  $("empty-dropzone").addEventListener("keydown", (event) => { if (event.key === "Enter") selectRenderFile(); });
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
  initChat(currentId, updateProject);
  initSidebarResize();
  refreshList().then(openFromHash).catch((error) => showError(error.message));
}

init();
