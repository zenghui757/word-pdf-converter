/**
 * engines.js —— 渲染引擎下拉框
 */
import { $ } from "./dom.js";
import { api } from "./api.js";

function loadEngines() {
  const engineSelect = $("engineSelect");
  api("/api/engines").then((res) => {
    engineSelect.innerHTML = "";
    if (res.ok && res.engines && res.engines.length) {
      res.engines.forEach((e) => {
        const opt = document.createElement("option");
        opt.value = e.id;
        opt.textContent = e.name + " " + e.version;
        engineSelect.appendChild(opt);
      });
    } else {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "未检测到可用引擎";
      engineSelect.appendChild(opt);
    }
  }).catch(() => {
    engineSelect.innerHTML = '<option value="">引擎检测失败</option>';
  });
}

export function initEngines() {
  loadEngines();
}
