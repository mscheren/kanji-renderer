// Analysis list in the sidebar with inline rename and delete.

import { el, inlineEdit } from "./dom.js";
import { icon } from "./icons.js";

/**
 * Draw the analysis list.
 * @param {Object[]} analyses - Analyses from the API.
 * @param {number|null} activeId - The open analysis.
 * @param {{onOpen: (id) => void, onRename: (id, name) => void, onDelete: (analysis) => void}} handlers
 */
export function drawSidebar(analyses, activeId, handlers) {
  const list = document.getElementById("analysis-list");
  if (analyses.length === 0) {
    list.replaceChildren(el("p", { className: "hint", text: "No analyses yet." }));
    return;
  }
  list.replaceChildren(...analyses.map((analysis) => {
    const name = el("span", { className: "name", text: analysis.name, attrs: { title: analysis.name } });
    const rename = async (event) => {
      event.stopPropagation();
      const value = await inlineEdit(name, analysis.name);
      if (value && value !== analysis.name) handlers.onRename(analysis.id, value);
    };
    name.addEventListener("dblclick", rename);
    const actions = el("span", { className: "actions" }, [
      el("button", { className: "icon-button",
        attrs: { type: "button", title: "Rename", "aria-label": `Rename ${analysis.name}` }, on: { click: rename } },
      [icon("pencil")]),
      el("button", { className: "icon-button",
        attrs: { type: "button", title: "Delete", "aria-label": `Delete ${analysis.name}` },
        on: { click: (event) => { event.stopPropagation(); handlers.onDelete(analysis); } } },
      [icon("close")]),
    ]);
    return el("div", {
      className: `analysis-item${analysis.id === activeId ? " active" : ""}`,
      attrs: { role: "button", tabindex: "0" },
      on: {
        click: () => handlers.onOpen(analysis.id),
        keydown: (event) => { if (event.key === "Enter") handlers.onOpen(analysis.id); },
      },
    }, [name, actions]);
  }));
}
