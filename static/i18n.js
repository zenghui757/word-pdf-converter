/* Word PDF 转换器 · 多语言引擎（无外部依赖，纯静态文件）
 *
 * 结构：
 *   /static/locales/<lang>.js   各语言词表（键 = 简体中文原文，{x} 为占位符）
 *   /static/i18n.js             本文件：语言检测、查词、模板匹配、DOM 适配、切换事件
 *
 * 两个核心 API：
 *   WPC_I18N.t(key, vars)   按词条翻译并填充变量（界面主动调用，如 window.confirm）
 *   WPC_I18N.tr(text)       翻译任意中文文本（含服务端返回的整句/带变量模板），
 *                           模板中的变量会递归翻译，因此动态文案无需在 JS 里硬编码译文
 *
 * DOM 适配层：遍历文本节点与 title / placeholder / aria-label，
 * 重复执行幂等（按源文本缓存），MutationObserver 自动翻译后插入的内容；
 * 带 data-i18n-skip 的子树跳过；TEXTAREA 只翻译属性、不翻译正文。
 */
(function () {
  'use strict';

  var LANGS = [
    { code: 'zh-CN', label: '简体中文' },
    { code: 'zh-TW', label: '繁體中文' },
    { code: 'en', label: 'English' },
    { code: 'ja', label: '日本語' },
    { code: 'ko', label: '한국어' },
    { code: 'es', label: 'Español' },
    { code: 'ru', label: 'Русский' }
  ];
  var STORAGE_KEY = 'wpc_lang';
  var FALLBACK = 'en';
  var LOCALES = window.__WPC_LOCALES__ || {};
  var DICTS = { 'zh-CN': null, 'zh-TW': LOCALES['zh-TW'], en: LOCALES.en, ja: LOCALES.ja, ko: LOCALES.ko, es: LOCALES.es, ru: LOCALES.ru };
  var SUPPORTED = LANGS.map(function (l) { return l.code; });
  var SOURCE_KEYS = Object.keys(LOCALES.en || {});
  var CJK = /[\u3400-\u9fff\uf900-\ufaff]/;

  // ---------- 语言检测 ----------
  function detect() {
    try {
      var saved = localStorage.getItem(STORAGE_KEY);
      if (saved && SUPPORTED.indexOf(saved) >= 0) return saved;
    } catch (e) {}
    var nav = String(navigator.language || 'zh-CN').toLowerCase();
    if (nav.indexOf('zh') === 0) return /tw|hk|mo|hant/.test(nav) ? 'zh-TW' : 'zh-CN';
    if (nav.indexOf('ja') === 0) return 'ja';
    if (nav.indexOf('ko') === 0) return 'ko';
    if (nav.indexOf('es') === 0) return 'es';
    if (nav.indexOf('ru') === 0) return 'ru';
    if (nav.indexOf('en') === 0) return 'en';
    return 'zh-CN';
  }

  var lang = detect();

  // ---------- 精确查词（兼容忽略空白） ----------
  function strip(s) { return String(s).replace(/\s+/g, ''); }
  var normCache = {};
  function normDict(code) {
    if (!normCache[code]) {
      var d = DICTS[code] || {}, o = {};
      for (var k in d) o[strip(k)] = d[k];
      normCache[code] = o;
    }
    return normCache[code];
  }

  function exactLookup(text, code) {
    var d = DICTS[code];
    if (!d) return null;
    if (d[text] != null) return d[text];
    var nd = normDict(code);
    var n = strip(text);
    if (nd[n] != null) return nd[n];
    return null;
  }

  // ---------- 模板词条：从源键自动生成匹配规则 ----------
  var TEMPLATES = [];
  (function buildTemplates() {
    for (var i = 0; i < SOURCE_KEYS.length; i++) {
      var key = SOURCE_KEYS[i];
      if (!/\{[a-z]+\}/.test(key)) continue;
      var parts = key.split(/(\{[a-z]+\})/g);
      var vars = [], re = '', litLen = 0;
      for (var j = 0; j < parts.length; j++) {
        var p = parts[j];
        if (/^\{[a-z]+\}$/.test(p)) {
          vars.push(p.slice(1, -1));
          re += '([\\s\\S]+?)';
        } else {
          litLen += p.length;
          re += p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+');
        }
      }
      TEMPLATES.push({ key: key, vars: vars, re: new RegExp('^' + re + '$'), litLen: litLen });
    }
    TEMPLATES.sort(function (a, b) {
      return b.litLen - a.litLen || b.vars.length - a.vars.length;
    });
  })();

  function fill(tmpl, map) {
    return String(tmpl).replace(/\{([a-z]+)\}/g, function (m, name) {
      return map && map[name] != null ? map[name] : m;
    });
  }

  // 模板变量递归翻译：用于服务端拼接的中文片段（如规则名、角落名、嵌套错误信息）
  function translateArg(value, depth) {
    if (value.indexOf(' / ') >= 0) {
      // 例如「已安装 · 桌面快捷方式 / 开始菜单」这类用分隔符拼接的标签
      var segs = value.split(' / ').map(function (x) { return tr(x, depth); });
      if (segs.join(' / ') !== value) return segs.join(' / ');
    }
    if (value.indexOf('、') >= 0) {
      // 服务端用「、」拼接多个名称（如包名列表），按目标语言换成逗号
      var items = value.split('、').map(function (x) { return tr(x, depth); });
      var sep = lang === 'ja' || lang === 'zh-TW' ? '、' : ', ';
      return items.join(sep);
    }
    return tr(value, depth);
  }

  // ---------- 对外：翻译任意中文文本 ----------
  function tr(text, depth) {
    depth = depth || 0;
    if (text == null) return text;
    var s = String(text);
    if (!s || lang === 'zh-CN') return s;
    if (depth > 4) return s;
    var trimmed = s.replace(/^\s+|\s+$/g, '');
    if (!trimmed || !CJK.test(trimmed)) return s;

    var hit = exactLookup(trimmed, lang);
    if (hit == null) hit = exactLookup(trimmed, FALLBACK);
    if (hit != null) return hit;

    for (var i = 0; i < TEMPLATES.length; i++) {
      var tpl = TEMPLATES[i];
      var m = tpl.re.exec(trimmed);
      if (!m) continue;
      var map = {};
      for (var j = 0; j < tpl.vars.length; j++) {
        map[tpl.vars[j]] = translateArg(m[j + 1].replace(/^\s+|\s+$/g, ''), depth + 1);
      }
      var textTpl = (DICTS[lang] && DICTS[lang][tpl.key]) || (DICTS[FALLBACK] && DICTS[FALLBACK][tpl.key]) || tpl.key;
      return fill(textTpl, map);
    }

    // 前缀词条 + 后缀（如引擎名 "WPS 文字 12.1"）：前缀命中词条就翻译前缀
    var parts = trimmed.split(/\s+/);
    for (var k = parts.length - 1; k >= 1; k--) {
      var prefix = parts.slice(0, k).join(' ');
      var ph = exactLookup(prefix, lang);
      if (ph == null) ph = exactLookup(prefix, FALLBACK);
      if (ph != null) return ph + trimmed.slice(prefix.length);
    }
    return s;
  }

  // ---------- 对外：按词条键翻译并填变量 ----------
  function t(key, vars) {
    if (key == null) return '';
    var s = String(key);
    if (lang !== 'zh-CN') {
      var hit = (DICTS[lang] && DICTS[lang][s] != null) ? DICTS[lang][s] : null;
      if (hit == null && DICTS[FALLBACK]) hit = DICTS[FALLBACK][s] != null ? DICTS[FALLBACK][s] : null;
      if (hit != null) s = hit;
    }
    return vars ? fill(s, vars) : s;
  }

  // ---------- DOM 适配层 ----------
  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, CODE: 1, PRE: 1 };
  var TEXT_SKIP_TAGS = { TEXTAREA: 1 };
  var ATTRS = ['title', 'placeholder', 'aria-label'];

  function skipped(el, forText) {
    var p = el;
    while (p && p.nodeType === 1) {
      if (p.hasAttribute && p.hasAttribute('data-i18n-skip')) return true;
      if (SKIP_TAGS[p.tagName]) return true;
      if (forText && TEXT_SKIP_TAGS[p.tagName]) return true;
      p = p.parentNode;
    }
    return false;
  }

  function translateText(node) {
    var parent = node.parentNode;
    if (!parent || parent.nodeType !== 1) return;
    if (skipped(parent, true)) return;
    if (node.__i18nOut !== undefined && node.nodeValue !== node.__i18nOut) {
      node.__i18nSrc = node.nodeValue;
      node.__i18nOut = undefined;
    }
    var src = node.__i18nSrc !== undefined ? node.__i18nSrc : node.nodeValue;
    if (src == null) return;
    var m = String(src).match(/^(\s*)([\s\S]*?)(\s*)$/);
    var core = m[2];
    if (!core || !CJK.test(core)) return;
    node.__i18nSrc = src;
    var out = tr(core);
    var finalText = m[1] + out + m[3];
    node.__i18nOut = finalText;
    if (node.nodeValue !== finalText) node.nodeValue = finalText;
  }

  function translateAttr(el, name) {
    var val = el.getAttribute(name);
    if (val == null) return;
    if (!el.__i18nAttrs) el.__i18nAttrs = {};
    var store = el.__i18nAttrs;
    // 先找源文本（翻译后可能不再含汉字，切换语言时必须仍能重译）
    if (store[name + '_out'] !== undefined && val !== store[name + '_out']) {
      store[name] = val;
      delete store[name + '_out'];
    }
    var src = store[name] !== undefined ? store[name] : val;
    if (!CJK.test(src)) return;
    store[name] = src;
    var out = tr(src);
    store[name + '_out'] = out;
    if (val !== out) el.setAttribute(name, out);
  }

  function walk(root) {
    if (!root || root.nodeType !== 1) return;
    if (skipped(root, false)) return;
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var n;
    while ((n = w.nextNode())) translateText(n);
    var els = [];
    if (root.matches && root.matches('[title],[placeholder],[aria-label]')) els.push(root);
    var list = root.querySelectorAll ? root.querySelectorAll('[title],[placeholder],[aria-label]') : [];
    for (var i = 0; i < list.length; i++) els.push(list[i]);
    els.forEach(function (el) {
      if (skipped(el, false)) return;
      ATTRS.forEach(function (a) { if (el.hasAttribute(a)) translateAttr(el, a); });
    });
  }

  function applyAll() {
    if (document.body) walk(document.body);
    var docTitle = tr('Word PDF转换器');
    if (document.title !== docTitle) document.title = docTitle;
    var sel = document.getElementById('langSelect');
    if (sel) sel.value = lang;
    document.documentElement.setAttribute('lang', lang);
  }

  function setLang(code) {
    if (SUPPORTED.indexOf(code) < 0) return;
    lang = code;
    try { localStorage.setItem(STORAGE_KEY, code); } catch (e) {}
    applyAll();
    try {
      document.dispatchEvent(new CustomEvent('wpc:langchange', { detail: { lang: code } }));
    } catch (e) {}
  }

  function start() {
    applyAll();
    var sel = document.getElementById('langSelect');
    if (sel) {
      sel.innerHTML = '';
      LANGS.forEach(function (l) {
        var o = document.createElement('option');
        o.value = l.code;
        o.textContent = l.label;
        sel.appendChild(o);
      });
      sel.value = lang;
      sel.addEventListener('change', function () { setLang(sel.value); });
    }
    var scheduled = false;
    var obs = new MutationObserver(function () {
      if (scheduled) return;
      scheduled = true;
      requestAnimationFrame(function () { scheduled = false; applyAll(); });
    });
    if (document.body) {
      obs.observe(document.body, {
        childList: true,
        subtree: true,
        characterData: true,
        attributes: true,
        attributeFilter: ATTRS
      });
    }
  }

  window.WPC_I18N = {
    t: t,
    tr: tr,
    setLang: setLang,
    getLang: function () { return lang; },
    start: start,
    LANGS: LANGS
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
