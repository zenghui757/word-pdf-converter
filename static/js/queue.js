/**
 * queue.js —— 文件队列：上传、卡片渲染、拖动排序、移除与清空
 */
import { $, escHtml, fmtSize } from "./dom.js";
import { api, uploadOne } from "./api.js";
import { state } from "./state.js";
import { showToast } from "./ui.js";
import { updateGoButton } from "./options.js";

let dragId = null;

// 排序动画：先记下卡片旧位置，重排后再让每张卡片从旧位置滑到新位置
// （被拖动的那张略微放大归位，其余卡片顺势让位）。
const REDUCED_MOTION = !!(window.matchMedia &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches);

function snapshotCards() {
  const map = {};
  Array.prototype.forEach.call($("fileGrid").children, (el) => {
    if (el.classList.contains("card")) {
      map[el.dataset.id] = el.getBoundingClientRect();
    }
  });
  return map;
}

function animateCards(before, heroId) {
  if (REDUCED_MOTION || !before) return;
  const fileGrid = $("fileGrid");
  Array.prototype.forEach.call(fileGrid.children, (el) => {
    if (!el.classList.contains("card")) return;
    const old = before[el.dataset.id];
    if (!old) {
      // 新加入的卡片：淡入 + 轻微放大
      if (el.animate) {
        el.animate([
          { opacity: 0, transform: "scale(.86)" },
          { opacity: 1, transform: "scale(1)" }
        ], { duration: 230, easing: "cubic-bezier(.2,.8,.3,1)" });
      }
      return;
    }
    const now = el.getBoundingClientRect();
    const dx = old.left - now.left;
    const dy = old.top - now.top;
    if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
    if (!el.animate) return;
    const isHero = heroId && el.dataset.id === heroId;
    el.animate([
      { transform: "translate(" + dx + "px," + dy + "px)" + (isHero ? " scale(.95)" : "") },
      { transform: "translate(0px,0px) scale(1)" }
    ], {
      duration: isHero ? 360 : 300,
      easing: "cubic-bezier(.22,.61,.36,1)"
    });
    // 被拖动卡片的序号轻微弹一下，提示新的顺序
    const order = el.querySelector(".order");
    if (isHero && order && order.animate) {
      order.animate([
        { transform: "scale(1.6)", opacity: .35 },
        { transform: "scale(1)", opacity: 1 }
      ], { duration: 420, easing: "ease-out" });
    }
  });
}

function removeFile(id) {
  api("/api/files/" + id, { method: "DELETE" }).then((res) => {
    if (res.ok) {
      const before = snapshotCards();
      state.files = state.files.filter((f) => f.id !== id);
      render(before);
    } else {
      showToast(res.error || "移除失败", true);
    }
  });
}

/** 渲染文件卡片（before/heroId 用于拖动排序动画） */
export function render(before, heroId) {
  const fileGrid = $("fileGrid");
  fileGrid.innerHTML = "";
  $("emptyTip").style.display = state.files.length ? "none" : "block";
  state.files.forEach((f, idx) => {
    const card = document.createElement("div");
    card.className = "card";
    card.draggable = true;
    card.dataset.id = f.id;
    card.innerHTML =
      '<span class="order">' + (idx + 1) + '</span>' +
      '<button class="del" title="移除">×</button>' +
      '<div class="doc-icon' + (f.kind === "pdf" ? ' pdf' : '') + '">' +
      (f.kind === "pdf" ? '📕' : '📄') + '</div>' +
      '<div class="name" title="' + escHtml(f.name) + '">' + escHtml(f.name) + '</div>' +
      '<div class="size">' + fmtSize(f.size) + '</div>';
    card.querySelector(".del").onclick = (ev) => {
      ev.stopPropagation();
      removeFile(f.id);
    };
    // 拖动排序
    card.addEventListener("dragstart", (ev) => {
      dragId = f.id;
      card.classList.add("dragging");
      if (ev.dataTransfer) {
        ev.dataTransfer.effectAllowed = "move";
        try { ev.dataTransfer.setData("text/plain", f.id); } catch (e) {}
      }
    });
    card.addEventListener("dragend", () => {
      dragId = null;
      document.querySelectorAll(".card").forEach((c) => {
        c.classList.remove("dragging", "drag-over");
      });
    });
    card.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = "move";
      if (dragId && dragId !== f.id) card.classList.add("drag-over");
    });
    card.addEventListener("dragleave", () => {
      card.classList.remove("drag-over");
    });
    card.addEventListener("drop", (ev) => {
      ev.preventDefault();
      card.classList.remove("drag-over");
      if (!dragId || dragId === f.id) return;
      const from = state.files.findIndex((x) => x.id === dragId);
      const to = state.files.findIndex((x) => x.id === f.id);
      if (from < 0 || to < 0) return;
      const before = snapshotCards();
      const movedId = dragId;
      const moved = state.files.splice(from, 1)[0];
      state.files.splice(to, 0, moved);
      render(before, movedId);
      api("/api/reorder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ids: state.files.map((x) => x.id) })
      });
    });
    fileGrid.appendChild(card);
  });
  updateGoButton();
  animateCards(before, heroId);
}

function uploadFiles(fileList) {
  const arr = Array.from(fileList);
  if (!arr.length) return;
  let chain = Promise.resolve();
  arr.forEach((file) => {
    chain = chain
      .then(() => uploadOne(file))
      .then((res) => {
        if (res.ok && res.file) {
          const before = snapshotCards();
          state.files.push(res.file);
          render(before, res.file.id);
        } else {
          showToast(res.error || ("上传失败：" + file.name), true);
        }
      });
  });
}

export function initQueue() {
  const dropzone = $("dropzone");
  const fileInput = $("fileInput");

  // ---------- 拖放区 ----------
  dropzone.addEventListener("click", () => { fileInput.click(); });
  fileInput.addEventListener("change", () => {
    uploadFiles(fileInput.files);
    fileInput.value = "";
  });
  ["dragenter", "dragover"].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((ev) => {
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer && e.dataTransfer.files.length) {
      uploadFiles(e.dataTransfer.files);
    }
  });
  // 阻止浏览器默认打开文件
  window.addEventListener("dragover", (e) => { e.preventDefault(); });
  window.addEventListener("drop", (e) => { e.preventDefault(); });

  // 清空队列
  $("btnClear").addEventListener("click", () => {
    if (state.busy) return;
    api("/api/clear", { method: "POST" }).then((res) => {
      if (res.ok) {
        state.files = [];
        render();
        showToast("队列已清空");
      }
    });
  });

  render();
}
