/**
 * dom.js —— DOM 查询与格式化等无状态小工具
 */
export const $ = (id) => document.getElementById(id);

/** HTML 转义：文件名/路径拼进 innerHTML 前使用 */
export function escHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[c]));
}

/** 字节数格式化为 B / KB / MB */
export function fmtSize(n) {
  if (n < 1024) return n + " B";
  if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
  return (n / 1048576).toFixed(1) + " MB";
}
