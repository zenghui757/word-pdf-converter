/**
 * ui.js —— 提示条与进度条等通用反馈组件
 */
import { $ } from "./dom.js";

let toastTimer = null;

/** 使用多语言引擎翻译任意中文文案（无引擎时原样返回） */
export function trText(text) {
  return window.WPC_I18N ? window.WPC_I18N.tr(text) : text;
}

/** 顶部轻提示：msg 传中文原文，由 trText 按当前语言翻译 */
export function showToast(msg, isErr) {
  const toast = $("toast");
  toast.textContent = trText(msg);
  toast.className = "toast show" + (isErr ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.className = "toast"; }, 2600);
}

/** 更新进度文字（传中文原文） */
export function setProgressMsg(text) {
  $("progressMsg").textContent = trText(text || "");
}

/** 更新进度条百分比（0-100） */
export function setProgressPct(pct) {
  $("progressBar").style.width = pct + "%";
}
