/**
 * api.js —— 后端接口访问层
 *
 * 统一附带会话令牌（meta[name=csrf-token]，由服务端渲染时注入）与界面语言头。
 * 页面模块不直接拼 fetch 请求头，后端接口变更只需改这里。
 */
function csrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.content : "";
}

function uiLang() {
  return window.WPC_I18N ? window.WPC_I18N.getLang() : "zh-CN";
}

/** 通用 JSON API 调用 */
export function api(url, opts = {}) {
  const headers = new Headers(opts.headers || {});
  headers.set("X-CSRF-Token", csrfToken());
  headers.set("X-UILang", uiLang());
  opts.headers = headers;
  return fetch(url, opts).then((r) => r.json());
}

/** 上传单个文件（multipart），返回后端 JSON */
export function uploadOne(file) {
  const fd = new FormData();
  fd.append("file", file, file.name);
  return fetch("/api/upload", {
    method: "POST",
    headers: {
      "X-Filename": encodeURIComponent(file.name),
      "X-CSRF-Token": csrfToken(),
      "X-UILang": uiLang()
    },
    body: fd
  }).then((r) => r.json());
}
