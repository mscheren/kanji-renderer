// Analysis list in the sidebar (called projects in the code and API) with inline rename and delete.

import { el, inlineEdit } from "./dom.js";

/**
 * Draw the analysis list.
 * @param {Object[]} projects - Projects from the API.
 * @param {number|null} activeId - The open project.
 * @param {{onOpen: (id) => void, onRename: (id, name) => void, onDelete: (project) => void}} handlers
 */
export function drawSidebar(projects, activeId, handlers) {
  const list = document.getElementById("project-list");
  if (projects.length === 0) {
    list.replaceChildren(el("p", { className: "hint", text: "No analyses yet." }));
    return;
  }
  list.replaceChildren(...projects.map((project) => {
    const name = el("span", { className: "name", text: project.name, attrs: { title: project.name } });
    const rename = async (event) => {
      event.stopPropagation();
      const value = await inlineEdit(name, project.name);
      if (value && value !== project.name) handlers.onRename(project.id, value);
    };
    name.addEventListener("dblclick", rename);
    const actions = el("span", { className: "actions" }, [
      el("button", { className: "icon-button", text: "\u270E",
        attrs: { type: "button", title: "Rename", "aria-label": `Rename ${project.name}` }, on: { click: rename } }),
      el("button", { className: "icon-button", text: "\u2715",
        attrs: { type: "button", title: "Delete", "aria-label": `Delete ${project.name}` },
        on: { click: (event) => { event.stopPropagation(); handlers.onDelete(project); } } }),
    ]);
    return el("div", {
      className: `project-item${project.id === activeId ? " active" : ""}`,
      attrs: { role: "button", tabindex: "0" },
      on: {
        click: () => handlers.onOpen(project.id),
        keydown: (event) => { if (event.key === "Enter") handlers.onOpen(project.id); },
      },
    }, [name, actions]);
  }));
}
