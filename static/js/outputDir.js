/**
 * outputDir.js —— 输出目录设置（输入框、应用、恢复默认、系统文件夹选择框）
 */
import { $ } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showToast } from "./ui.js";

function loadOutputDir() {
  api("/api/output").then((res) => {
    if (res.ok) {
      const outDirInput = $("outDirInput");
      outDirInput.value = res.output_dir;
      state.outDirNow = res.output_dir;
      outDirInput.title = "当前输出目录\n默认：" + res.default_dir;
    }
  }).catch(() => {});
}

function applyOutputDir(path) {
  api("/api/set-output", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path: path })
  }).then((res) => {
    if (res.ok) {
      const outDirInput = $("outDirInput");
      outDirInput.value = res.output_dir;
      state.outDirNow = res.output_dir;
      outDirInput.title = "当前输出目录";
      showToast(path ? "输出目录已更新" : "已恢复默认（下载文件夹）");
    } else {
      showToast(res.error || "设置失败", true);
    }
  });
}

export function initOutputDir() {
  const outDirInput = $("outDirInput");

  $("btnBrowseOut").addEventListener("click", () => {
    showToast("请在弹出的对话框中选择文件夹…");
    api("/api/browse-folder", { method: "POST" }).then((res) => {
      if (res.ok && res.cancelled) return;
      if (res.ok) {
        outDirInput.value = res.output_dir;
        state.outDirNow = res.output_dir;
        showToast("输出目录已更新");
      } else {
        showToast(res.error || "打开对话框失败，请手动输入路径", true);
      }
    }).catch(() => {
      showToast("打开对话框失败，请手动输入路径", true);
    });
  });

  $("btnApplyOut").addEventListener("click", () => {
    applyOutputDir(outDirInput.value.trim());
  });
  $("btnResetOut").addEventListener("click", () => {
    applyOutputDir("");
  });
  outDirInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") applyOutputDir(outDirInput.value.trim());
  });

  loadOutputDir();
}
