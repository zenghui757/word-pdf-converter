/**
 * options.js —— 操作栏状态联动（处理方式 / 输出类型 / 区分点参数 / 结果摘要）
 *
 * 区分点设置会持久化到后端（config.json 的 marks 键），下次启动自动恢复。
 */
import { $ } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showToast } from "./ui.js";

let dotDefaultTitle = "";

function hasPdfFile() {
  return state.files.some((f) => f.kind === "pdf");
}

/** 根据当前队列与参数刷新控件状态、区分点可用性与“开始转换”的结果摘要 */
export function updateGoButton() {
  const merging = $("modeMerge").checked;
  const typeSelect = $("typeSelect");
  const hasPdf = hasPdfFile();

  // 仅“合并为一份”时需要选择输出类型与文件名
  $("typeField").classList.toggle("is-hidden", !merging);
  $("nameField").classList.toggle("is-hidden", !merging);

  // 队列中含 PDF 时不允许输出 DOCX（PDF 无法反向合并为 Word 文档）
  const docxOpt = typeSelect.querySelector('option[value="docx"]');
  if (docxOpt) docxOpt.disabled = hasPdf;
  if (hasPdf && typeSelect.value === "docx") {
    typeSelect.value = "pdf";
    showToast("队列中包含 PDF，输出类型已切换为 PDF", true);
  }

  // 区分点只对“合并为一份 + 类型 PDF”有意义（DOCX 不打点、分别输出也不打点）
  const dotsOn = merging && typeSelect.value === "pdf";
  ["dotField", "dotSchemeField", "dotPosField", "dotSizeField", "dotInsetField"]
    .forEach((id) => $(id).classList.toggle("disabled", !dotsOn));
  $("dotField").title = dotsOn ? dotDefaultTitle : "仅“合并为一份 + 类型 PDF”时可用";

  // 主按钮固定“开始转换”，这里用一句话说明本次会做什么
  const n = state.files.length;
  let hint = "";
  if (n > 0) {
    if (merging) {
      hint = typeSelect.value === "pdf"
        ? `将 ${n} 个文件合并为 1 个 PDF`
        : `将 ${n} 个文件合并为 1 个 DOCX`;
    } else if (state.files.every((f) => f.kind === "pdf")) {
      hint = `将 ${n} 个 PDF 原样复制输出`;
    } else {
      hint = `将 ${n} 个文件分别转为 PDF`;
    }
  }
  $("actionHint").textContent = hint;
}

function applyMarkSettings(m) {
  if (!m) return;
  const ids = { scheme: "dotScheme", corner: "dotPos", size_mm: "dotSize", inset_mm: "dotInset" };
  Object.keys(ids).forEach((key) => {
    const el = $(ids[key]);
    if (!el || m[key] === undefined || m[key] === null) return;
    const s = String(m[key]);
    for (let i = 0; i < el.options.length; i++) {
      if (el.options[i].value === s) { el.value = s; return; }
    }
  });
}

function loadMarkSettings() {
  api("/api/marks").then((res) => {
    if (res.ok && res.marks) applyMarkSettings(res.marks);
  }).catch(() => { /* 读不到就用默认值 */ });
}

function saveMarksSettings() {
  api("/api/marks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scheme: $("dotScheme").value,
      corner: $("dotPos").value,
      size_mm: parseFloat($("dotSize").value),
      inset_mm: parseFloat($("dotInset").value)
    })
  }).catch(() => { /* 保存失败不影响本次使用 */ });
}

export function initOptions() {
  dotDefaultTitle = $("dotField").getAttribute("title") || "";

  ["modeMerge", "modeEach", "typeSelect"].forEach((id) => {
    $(id).addEventListener("change", updateGoButton);
  });
  ["dotScheme", "dotPos", "dotSize", "dotInset"].forEach((id) => {
    $(id).addEventListener("change", saveMarksSettings);
  });
  loadMarkSettings();
}
