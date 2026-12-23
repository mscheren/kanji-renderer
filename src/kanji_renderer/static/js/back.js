// Back button of the Android shell, which calls window.kanjiRenderer.back().

import { closeDrawer } from "./drawer.js";
import { closeSheet } from "./sheet.js";

/** One step back: sheet, drawer, open analysis. Returns false if there is nothing left, so the shell can exit. */
function back() {
  if (closeSheet() || closeDrawer()) return true;
  if (!location.hash) return false;
  location.hash = "";
  return true;
}

export function initBack() {
  window.kanjiRenderer = { back };
}
