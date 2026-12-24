/**
 * state.js —— 前端共享状态（唯一数据源）
 *
 * 只存数据，不放业务逻辑；各功能模块通过 import 读写，避免散落的全局变量。
 */
export const state = {
  /** 队列文件：[{ id, name, size, kind }] */
  files: [],
  /** 是否有转换任务进行中（防止重复提交） */
  busy: false,
  /** 最近一次完成的任务（暂存结果），供下载/结果区使用 */
  currentTask: null,
  /** 当前输出目录（用于结果提示） */
  outDirNow: "",
  /** 已保存文件：`${taskId}:${index}` -> 绝对路径 */
  savedPaths: {}
};
