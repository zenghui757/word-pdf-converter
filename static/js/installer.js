/**
 * installer.js —— 一键安装 / 一键卸载（状态显示与操作日志）
 */
import { $ } from "./dom.js";
import { api } from "./api.js";
import { showToast, trText } from "./ui.js";

function renderInstallStatus(st) {
  if (!st) return;
  const bits = [];
  if (st.desktop_shortcut) bits.push("桌面快捷方式");
  if (st.start_menu_shortcut) bits.push("开始菜单");
  if (st.registry) bits.push("系统登记");
  $("installState").textContent = bits.length ? ("已安装 · " + bits.join(" / ")) : "未安装";
  $("installDot").className = "dot" + (bits.length ? " on" : "");
  $("btnUninstall").disabled = !bits.length;
}

function loadInstallStatus() {
  api("/api/install/status").then((res) => {
    if (res.ok) renderInstallStatus(res.status);
    else $("installState").textContent = "安装状态未知";
  }).catch(() => {
    $("installState").textContent = "安装状态未知";
  });
}

function showInstallLog(lines, fallback) {
  // 逐行写入 DOM，由 i18n 适配层按行翻译（切换语言时也能重新翻译）
  const arr = (lines && lines.length) ? lines : [fallback || ""];
  const installLog = $("installLog");
  installLog.innerHTML = "";
  arr.forEach((line) => {
    const row = document.createElement("div");
    row.textContent = line || " ";
    installLog.appendChild(row);
  });
  installLog.style.display = "block";
  installLog.scrollTop = installLog.scrollHeight;
}

export function initInstaller() {
  $("btnInstall").addEventListener("click", () => {
    const btnInstall = $("btnInstall");
    const btnUninstall = $("btnUninstall");
    btnInstall.disabled = true;
    btnUninstall.disabled = true;
    showInstallLog(["正在安装…"], "");
    api("/api/install", { method: "POST" }).then((res) => {
      showInstallLog(res.log, res.error || "");
      if (res.ok) {
        renderInstallStatus(res.status);
        showToast("安装完成");
      } else {
        showToast("安装未完全成功，请查看日志", true);
      }
    }).catch((e) => {
      showInstallLog([], "安装失败：" + e);
      showToast("安装失败", true);
    }).then(() => {
      btnInstall.disabled = false;
      loadInstallStatus();
    });
  });

  $("btnUninstall").addEventListener("click", () => {
    const confirmMsg = trText("确定要卸载吗？\n\n" +
      "将删除：桌面 / 开始菜单快捷方式、系统卸载登记项、配置与缓存。\n" +
      "程序文件与 Python 依赖会保留（要彻底删除，请关掉程序后运行" +
      "「一键卸载.bat」）。");
    if (!window.confirm(confirmMsg)) return;
    const btnInstall = $("btnInstall");
    const btnUninstall = $("btnUninstall");
    btnInstall.disabled = true;
    btnUninstall.disabled = true;
    showInstallLog(["正在卸载…"], "");
    api("/api/uninstall", { method: "POST" }).then((res) => {
      showInstallLog(res.log, res.error || "");
      if (res.ok) {
        renderInstallStatus(res.status);
        showToast("已卸载");
      } else {
        showToast("卸载未完全成功，请查看日志", true);
      }
    }).catch((e) => {
      showInstallLog([], "卸载失败：" + e);
      showToast("卸载失败", true);
    }).then(() => {
      btnInstall.disabled = false;
      loadInstallStatus();
    });
  });

  loadInstallStatus();
}
