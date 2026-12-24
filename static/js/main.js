/**
 * main.js —— 前端入口：装配各功能模块并触发初始加载
 *
 * 模块依赖方向（单向，无循环）：
 *   dom/api/state/ui  →  engines / options / queue / result / task / outputDir / installer → main
 */
import { initEngines } from "./engines.js";
import { initOptions } from "./options.js";
import { initQueue } from "./queue.js";
import { initResult } from "./result.js";
import { initTask } from "./task.js";
import { initOutputDir } from "./outputDir.js";
import { initInstaller } from "./installer.js";

initEngines();
initOutputDir();
initOptions();
initQueue();
initResult();
initTask();
initInstaller();
