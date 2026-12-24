/**
 * options.js —— 操作栏状态（合并开关 / 输出类型 / 区分点参数）与按钮文案联动
 *
 * 区分点设置会持久化到后端（config.json 的 marks 键），下次启动自动恢复。
 */
import { $ } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showToast } from "./ui.js";

function hasPdfFile() {
  return state.files.some((f) => f.kind === "pdf");
}

/** 根据当前队列与参数刷新各控件可用状态、按钮文案与提示 */
export function updateGoButton() {
  const mergeCheck = $("mergeCheck");
  const typeSelect = $("typeSelect");
  const nameField = $("nameField");
  const typeField = $("typeField");
  const btnGo = $("btnGo");

  const merging = mergeCheck.checked;
  const hasPdf = hasPdfFile();
  nameField.classList.toggle("disabled", !merging);
  typeField.classList.toggle("disabled", !merging);
  // 队列中含 PDF 时不允许输出 DOCX（PDF 无法反向合并为 Word 文档）
  typeSelect.options[0].disabled = hasPdf;
  if (hasPdf && typeSelect.value === "docx") {
    typeSelect.value = "pdf";
    showToast("队列中包含 PDF，输出类型已切换为 PDF", true);
  }
  // 区分点只对“合并为 PDF”有意义（DOCX 出的是 Word 文件，不打点）
  const dotsOn = merging && typeSelect.value === "pdf";
  ["dotField", "dotSchemeField", "dotPosField", "dotSizeField", "dotInsetField", "dotLandField"]
    .forEach((id) => $(id).classList.toggle("disabled", !dotsOn));
  $("dotField").title = dotsOn
    ? "合并后按源文件序号在页面角落打小黑点：第 1、3、5… 个文件 1 点，" +
      "第 2、4、6… 个文件 3 点"
    : "仅“合并为一份 + 类型 PDF”时可用";
  btnGo.textContent = merging
    ? (typeSelect.value === "pdf" ? "合并为 PDF" : "合并为 DOCX")
    : "全部转为 PDF";
  if (!merging && hasPdf && state.files.length &&
      state.files.every((f) => f.kind === "pdf")) {
    btnGo.textContent = "全部转出 PDF（拷贝）";
  }
}

function applyMarkSettings(m) {
  if (!m) return;
  const ids = { scheme: "dotScheme", corner: "dotPos", size_mm: "dotSize", inset_mm: "dotInset", landscape: "dotLand" };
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
      inset_mm: parseFloat($("dotInset").value),
      landscape: $("dotLand").value
    })
  }).catch(() => { /* 保存失败不影响本次使用 */ });
}

export function initOptions() {
  $("mergeCheck").addEventListener("change", updateGoButton);
  $("typeSelect").addEventListener("change", updateGoButton);
  ["dotScheme", "dotPos", "dotSize", "dotInset", "dotLand"]
    .forEach((id) => $(id).addEventListener("change", saveMarksSettings));
  loadMarkSettings();
}
