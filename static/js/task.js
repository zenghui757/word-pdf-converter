/**
 * task.js —— 发起转换任务与轮询进度
 */
import { $ } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showToast, setProgressMsg, setProgressPct } from "./ui.js";
import { showResult } from "./result.js";

function pollTask(tid) {
  const timer = setInterval(() => {
    api("/api/task/" + tid).then((res) => {
      if (!res.ok || !res.task) return;
      const t = res.task;
      const pct = t.total ? Math.round(t.done / t.total * 100) : 0;
      setProgressPct(pct);
      setProgressMsg(t.message || "");
      if (t.status === "done") {
        clearInterval(timer);
        state.busy = false;
        $("btnGo").disabled = false;
        setProgressPct(100);
        setProgressMsg("完成");
        showResult(t);
      } else if (t.status === "error") {
        clearInterval(timer);
        state.busy = false;
        $("btnGo").disabled = false;
        showToast(t.error || "处理失败", true);
        setProgressMsg("失败：" + (t.error || ""));
      }
    }).catch(() => { /* 忽略单次轮询失败 */ });
  }, 600);
}

export function initTask() {
  $("btnGo").addEventListener("click", () => {
    if (state.busy) return;
    if (!state.files.length) { showToast("请先添加文件", true); return; }
    const engine = $("engineSelect").value;
    // 纯 PDF 队列（单独转出/合并）不需要渲染引擎
    const needEngine = state.files.some((f) => f.kind !== "pdf");
    if (needEngine && !engine) { showToast("未检测到可用引擎", true); return; }
    const mergeCheck = $("mergeCheck");
    const typeSelect = $("typeSelect");
    let mode;
    if (!mergeCheck.checked) mode = "each_pdf";
    else mode = typeSelect.value === "pdf" ? "merge_pdf" : "merge_docx";

    state.busy = true;
    $("btnGo").disabled = true;
    state.currentTask = null;
    $("btnSaveAll").disabled = true;
    $("resultBox").style.display = "none";
    $("progressBox").style.display = "block";
    setProgressPct(0);
    setProgressMsg("任务已提交，正在启动引擎…");

    api("/api/convert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: mode,
        engine: engine,
        name: $("nameInput").value,
        marks: mode === "merge_pdf"
          ? {
              enabled: $("dotCheck").checked,
              scheme: $("dotScheme").value,
              corner: $("dotPos").value,
              size_mm: parseFloat($("dotSize").value),
              inset_mm: parseFloat($("dotInset").value),
              landscape: $("dotLand").value
            }
          : { enabled: false }
      })
    }).then((res) => {
      if (!res.ok) {
        showToast(res.error || "任务提交失败", true);
        state.busy = false;
        $("btnGo").disabled = false;
        return;
      }
      pollTask(res.task_id);
    }).catch((e) => {
      showToast("任务提交失败：" + e, true);
      state.busy = false;
      $("btnGo").disabled = false;
    });
  });
}
