/**
 * result.js —— 转换结果区：显示产物列表、区分点图例、保存到输出目录（下载）
 */
import { $, escHtml, fmtSize } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showToast } from "./ui.js";

function cornerName(c) {
  return ({ bl: "左下角", br: "右下角", tl: "左上角", tr: "右上角" })[c] || "左下角";
}

function marksLegend(task) {
  if (!task || !task.marks || !task.marks.enabled) return "";
  const size = task.marks.size_mm ? String(task.marks.size_mm) : "0.085";
  const inset = task.marks.inset_mm ? String(task.marks.inset_mm) : "6";
  const even0 = task.marks.scheme === "odd1_even0";
  const rule = even0
    ? "打点规则：第 1、3、5… 个文件 1 点，偶数文件不打点"
    : "打点规则：第 1、3、5… 个文件 1 点，第 2、4、6… 个文件 3 点";
  const tail = even0
    ? "只改奇数文件的页面，偶数文件原样保留"
    : "横向页面已统一转成竖版，点位固定在纸张同一位置";
  return '<div class="dim" style="margin-top:6px">' +
    "<div>🔖 已按源文件序号加区分点</div>" +
    "<div>" + rule + "</div>" +
    "<div>位置：" + cornerName(task.marks.corner) +
    "，点大小 " + escHtml(size) + "mm，距纸边 " + escHtml(inset) + "mm</div>" +
    "<div>" + tail + "</div>" +
    "</div>";
}

function markSaved(row, path) {
  row.querySelector(".saved").textContent = "✓ 已保存：" + path;
  const btn = row.querySelector("button");
  if (btn) { btn.textContent = "已下载"; btn.disabled = true; }
}

function saveToOutput(task, indices, row, btn) {
  if (btn) { btn.disabled = true; btn.textContent = "保存中…"; }
  api("/api/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task_id: task.id, indices: indices })
  }).then((res) => {
    if (!res.ok) {
      if (btn) { btn.disabled = false; btn.textContent = "下载"; }
      showToast(res.error || "下载失败", true);
      return;
    }
    res.saved.forEach((s) => {
      state.savedPaths[task.id + ":" + s.index] = s.path;
      const r = row || $("outList").children[s.index];
      if (r) markSaved(r, s.path);
    });
    if (state.outDirNow && res.output_dir) state.outDirNow = res.output_dir;
    const notSaved = task.outputs.some((_, i) => !state.savedPaths[task.id + ":" + i]);
    $("btnSaveAll").disabled = false;
    $("btnSaveAll").textContent = notSaved ? "全部下载" : "已全部下载";
    $("resultTitle").textContent = notSaved
      ? "✅ 转换完成 · 文件已暂存"
      : "✅ 转换完成 · 已下载";
    showToast(notSaved ? "下载完成" : "全部文件已保存到输出目录");
    if (state.outDirNow) {
      $("resultNote").innerHTML =
        "<div>✅ 已保存到：</div>" +
        "<div><b>" + escHtml(state.outDirNow) + "</b></div>" +
        '<div class="dim">可点击“打开输出文件夹”查看；文件可直接使用，不会再自动另存到别处。</div>' +
        marksLegend(task);
    }
  }).catch((e) => {
    if (btn) { btn.disabled = false; btn.textContent = "下载"; }
    showToast("下载失败：" + e, true);
  });
}

/** 展示转换完成的任务（暂存产物） */
export function showResult(task) {
  state.currentTask = task;
  const outList = $("outList");
  outList.innerHTML = "";
  $("resultNote").innerHTML =
    "<div>📦 文件已生成，暂存在本工具中（还没有保存到输出目录）。</div>" +
    '<div class="dim">点击下方“下载”后，才会保存到：</div>' +
    '<div class="dim"><b>' + escHtml(state.outDirNow || "") + "</b></div>" +
    '<div class="dim">暂存文件在工具退出时自动清理。</div>' +
    marksLegend(task);
  task.outputs.forEach((o, idx) => {
    const item = document.createElement("div");
    item.className = "out-item";
    item.innerHTML =
      "<span>📦</span><span>" + escHtml(o.name) + "</span>" +
      '<span class="size">' + fmtSize(o.size) + '</span>' +
      '<span class="saved"></span>' +
      '<button class="btn-mini" data-idx="' + idx + '">下载</button>';
    const btn = item.querySelector("button");
    btn.onclick = () => { saveToOutput(task, [idx], item, btn); };
    outList.appendChild(item);
  });
  $("btnSaveAll").disabled = !task.outputs.length;
  $("resultTitle").textContent = "✅ 转换完成 · 文件已暂存";
  const allSaved = task.outputs.every((_, i) => state.savedPaths[task.id + ":" + i]);
  $("btnSaveAll").textContent = allSaved && task.outputs.length ? "已全部下载" : "全部下载";
  const resultBox = $("resultBox");
  resultBox.style.display = "block";
  resultBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  // 已保存过的（重复展示时）回填状态
  task.outputs.forEach((_, i) => {
    const p = state.savedPaths[task.id + ":" + i];
    if (p && outList.children[i]) markSaved(outList.children[i], p);
  });
}

export function initResult() {
  $("btnSaveAll").addEventListener("click", () => {
    const task = state.currentTask;
    if (!task) return;
    const todo = [];
    task.outputs.forEach((_, i) => {
      if (!state.savedPaths[task.id + ":" + i]) todo.push(i);
    });
    if (!todo.length) { showToast("全部文件都已下载"); return; }
    saveToOutput(task, todo, null, null);
  });

  $("btnOpenDir").addEventListener("click", () => {
    api("/api/open-output", { method: "POST" }).then((res) => {
      if (!res.ok) showToast(res.error || "打开失败", true);
    });
  });
}
