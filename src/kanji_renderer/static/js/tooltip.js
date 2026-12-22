// Floating box with meaning and readings of a Kanji, shown on hover and keyboard focus.

import { el } from "./dom.js";

const tooltip = () => document.getElementById("kanji-tooltip");
const MARGIN = 10;
// Attribution required by the EDRDG licence for KANJIDIC2 data
const SOURCES = {
  dictionary: "Source: Jotoba (KANJIDIC2, EDRDG, CC BY-SA 4.0)",
  model: "Source: Gemini (no dictionary entry, may contain errors)",
};

function readingRow(label, values) {
  if (!values || values.length === 0) return [];
  return [el("dt", { text: label }), el("dd", { text: values.join("、") })];
}

function content(char, info) {
  if (!info) {
    return [el("div", { className: "tooltip-char", text: char }), el("p", { text: "No details available." })];
  }
  return [
    el("div", { className: "tooltip-char", text: char }),
    el("div", { className: "tooltip-meanings", text: info.meanings.join(", ") }),
    el("dl", {}, [
      ...readingRow("On'yomi", info.onyomi),
      ...readingRow("Kun'yomi", info.kunyomi),
      ...readingRow("Nanori", info.nanori),
    ]),
    info.source ? el("div", { className: "tooltip-source", text: SOURCES[info.source] || "" }) : null,
  ];
}

function position(box, anchor) {
  const rect = anchor.getBoundingClientRect();
  const width = box.offsetWidth;
  const height = box.offsetHeight;
  let left = rect.left + rect.width / 2 - width / 2;
  left = Math.max(MARGIN, Math.min(left, window.innerWidth - width - MARGIN));
  let top = rect.bottom + MARGIN;
  if (top + height > window.innerHeight - MARGIN) top = rect.top - height - MARGIN;
  box.style.left = `${left}px`;
  box.style.top = `${Math.max(MARGIN, top)}px`;
}

/**
 * Attach the tooltip to a Kanji element.
 * @param {HTMLElement} anchor - The element showing the character.
 * @param {string} char - The Kanji.
 * @param {Object|undefined} info - {meanings, onyomi, kunyomi, nanori} from the render result.
 */
export function attachTooltip(anchor, char, info) {
  const show = () => {
    const box = tooltip();
    box.replaceChildren(...content(char, info).filter(Boolean));
    box.hidden = false;
    position(box, anchor);
  };
  const hide = () => { tooltip().hidden = true; };
  anchor.addEventListener("mouseenter", show);
  anchor.addEventListener("focus", show);
  anchor.addEventListener("mouseleave", hide);
  anchor.addEventListener("blur", hide);
}

export function hideTooltip() {
  tooltip().hidden = true;
}
