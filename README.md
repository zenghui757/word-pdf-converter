# Word PDF转换器 v3.5

Windows 本机的 Word / PDF 批处理工具：**转换**、**合并**、**无损拼页**，全部在本地完成，
渲染交给机器上已装的 Microsoft Word 或 WPS 文字，**不联网、不上传文件**。

界面是本地网页（默认 `http://127.0.0.1:8790`），转换在本机后台线程执行。

> 面向使用者的完整手册见 [使用说明.txt](./使用说明.txt)（安装、一键装/卸、快捷键、常见问题）。

---

## 功能

| 能力 | 说明 |
| --- | --- |
| Word → PDF | `.doc/.docx/.docm/.rtf/.txt` 逐个转 PDF，队列内批量处理 |
| 多文档合并 | 每份文档从新页开始，输出 DOCX 或 PDF |
| PDF 合并 | 按页无损拼接，不重排版；保留原版页面朝向与尺寸，可选生成书签与区分页角标 |
| 多引擎 | 自动探测 Microsoft Word / WPS 文字，可手动指定 |
| 安全落地 | 产物先进系统临时目录暂存，用户点「保存」才写入输出文件夹 |

## 运行环境

- Windows 10 / 11
- Python 3.10+（实测 3.14）
- Microsoft Word（推荐）或带 COM 组件的 WPS 文字 —— 纯 PDF 合并不需要

## 快速开始

```bat
pip install -r requirements.txt
python app.py
```

首次启动 `app.py` 会自动补装 `pywin32` / `pypdf`，装完需重启一次。
也可双击 `一键安装.bat` 建立桌面与开始菜单快捷方式（写入 HKCU，不需要管理员权限）。

## 目录结构

```
app.py          入口：依赖自检、启动服务、打开浏览器
server.py       兼容门面（历史入口，实际实现已拆分到 wpc/）
engine.py       Word/WPS COM 引擎池：探测、转换、退出
pdftools.py     PDF 合并、书签、角标、页面操作（pypdf）
installer.py    兼容门面（安装/卸载实现已拆分到 wpc_install/）
wpc/            后端模块（按职责分层，单向依赖）
  constants.py  上传上限、端口候选、配置文件名
  paths.py      已知文件夹、桌面保护、输出目录校验
  settings.py   config.json 读写与区分点参数校验
  uploads.py    文件内容嗅探、multipart 解析、输出文件名
  worker.py     转换工作线程（唯一持有 COM 引擎的线程）
  handler.py    HTTP 路由与各 API 端点（Host/Origin/CSRF 校验）
  app.py        WebApp：应用状态、文件队列、任务表、生命周期
wpc_install/    安装/卸载模块（快捷方式、注册表、依赖、清理、CLI）
static/         单页前端（无构建、无外部依赖）
  index.html    页面结构
  styles.css    页面样式
  js/           原生 ES 模块：main / api / state / dom / ui / queue / options /
                task / result / outputDir / installer / engines
  i18n.js       多语言引擎：查词、模板变量匹配、DOM 适配、语言切换事件
  locales/      各语言词表（en / ja / ko / es / ru / zh-tw，每种语言一个文件）
```

后端依赖方向：`handler → app → worker → engine/pdftools`，配置/上传工具为无 COM 依赖的纯逻辑模块。
前端依赖方向：`dom / api / state / ui → 各功能模块 → main.js`（单向、无循环依赖）。

线程模型：HTTP 处理器**从不直接碰 COM**，所有引擎调用投递到唯一的 `Worker` 线程，
该线程 `CoInitialize()` 后持有引擎池 —— 规避 STA 跨线程报错。

## 多语言

界面支持 7 种语言：简体中文、繁體中文、English、日本語、한국어、Español、Русский
（顶栏右侧切换，选择保存在浏览器 `localStorage` 的 `wpc_lang`）。

- 词表在 `static/locales/<lang>.js`，**键是简体中文原文**，值为对应语言译文；
  `{x}`、`{corner}` 等为模板变量，`i18n.js` 会按词条自动生成匹配规则。
- 界面静态文本由 DOM 适配层自动翻译（文本节点 + `title` / `placeholder` / `aria-label`），
  动态文案与后端返回的中文消息（进度、错误、安装日志）由 `WPC_I18N.tr(text)` 整句/模板翻译，
  模板变量还会递归翻译（例如「位置：左下角…」里的角落名、嵌套错误原因）。
- 新增语言：在 `locales/` 新建 `<code>.js`（沿用中文键），在 `i18n.js` 的 `LANGS` / `DICTS`
  中登记该语言即可；语言下拉框自动生成。
- 繁体词表由简体键经 `zhconv` 转换生成；英文为缺失词条时的兜底。

## HTTP 接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/` | 前端页面 |
| GET | `/health` | 存活探测（`app.py` 用它判断是否已有实例在跑） |
| GET | `/api/files` | 当前队列 |
| GET | `/api/output` | 当前输出目录 |
| GET | `/api/engines` | 探测可用引擎 |
| GET | `/api/install/status` | 安装状态 |
| GET | `/api/marks` | 区分页角标设置 |
| GET | `/api/task/<id>` | 轮询任务进度 |
| GET | `/api/download/<task_id>/<index>` | 取暂存产物 |
| POST | `/api/upload` | 上传（multipart 或原始字节 + `X-Filename`，上限 200MB） |
| POST | `/api/convert` | 提交任务，`mode` 取 `each_pdf` / `merge_docx` / `merge_pdf`，返回 `task_id` |
| POST | `/api/save` | 把暂存产物写入输出目录 |
| POST | `/api/clear` / `/api/reorder` / `/api/marks` | 清空队列、调整顺序、保存角标设置 |
| POST | `/api/set-output` / `/api/browse-folder` / `/api/open-output` | 输出目录管理 |
| POST | `/api/install` / `/api/uninstall` | 一键安装 / 卸载 |
| DELETE | `/api/files/<id>` | 移除队列文件 |

## 安全设计

- **只绑 `127.0.0.1`**，不对外网开放。
- **Host / Origin 双重校验**：拒绝 Host 非本机、以及 Origin 来自外部站点或 `null` 的请求。
  本机端口常被 DNS rebinding 与 CSRF 盯上 —— 没有这道校验，任意网页都能悄悄调用
  `/api/install`（会提权装程序）或 `/api/clear`。
- **上传先卡 `Content-Length` 再读**，避免声称 200MB 上限却先把超大请求读进内存。
- 文件名一律 `basename` 后净化，扩展名与内容双向校验（`sniff_kind` 不信任后缀）。
- 同名产物自动追加 `_2`、`_3`，不覆盖已有文件。

## 已知限制

- 仅 Windows：依赖 Word/WPS 的 COM 接口，无跨平台渲染方案。
- 转换质量取决于本机 Word 版本，复杂排版（域代码、宏、嵌入对象）可能与原稿有偏差。
- 长文档批量转换时 Word 实例会占用内存，队列过长建议分批。

## License

[MIT](./LICENSE) © 2026 zenghui757
