# -*- coding: utf-8 -*-
"""Word 引擎抽象：多引擎探测 + Word 对象模型封装（COM 自动化）。

本机安装的 Microsoft Word / WPS 文字（WPS 需注册 COM 组件）都会被探测到，
渲染操作与在电脑上直接用 Word 打开/导出使用的是同一个引擎。
"""
import os
import time

import pythoncom
import win32com.client

# ---- Word 常量（值来自 Microsoft.Office.Interop.Word 枚举）----
WD_SECTION_NEXT_PAGE = 2  # WdBreakType.wdSectionBreakNextPage
WD_EXPORT_PDF = 17       # WdExportFormat.wdExportFormatPDF
WD_EXPORT_ALL = 0        # WdExportRange.wdExportAllDocument
WD_EXPORT_OPT_PRINT = 0  # WdExportOptimizeFor.wdExportOptimizeForPrint
WD_EXPORT_DOC_CONTENT = 0  # WdExportItem.wdExportDocumentContent
WD_EXPORT_HEADING_BOOKMARKS = 1
WD_FORMAT_DOCX = 16      # WdSaveFormat.wdFormatDocumentDefault
WD_STAT_PAGES = 2        # WdStatistic.wdStatisticPages

WORD_EXTS = {".doc", ".docx", ".docm", ".rtf", ".txt", ".odt"}

# 候选引擎（ProgID, 显示名）。探测时逐个尝试，本机没有就自动跳过。
ENGINE_CANDIDATES = [
    ("Word.Application", "Microsoft Word"),
    ("KWPS.Application", "WPS 文字"),
    ("Kwps.Application", "WPS 文字"),
]


class WordEngineError(Exception):
    """引擎操作失败（带中文原因）。"""


class WordComEngine:
    """一个实例 = 一个独立的引擎进程，可复用于多个文档。

    COM 对象与创建它的线程绑定，不能跨线程使用；
    引擎实例统一由 EnginePool 在唯一的工作线程内创建和持有。
    """

    def __init__(self, prog_id, visible=False):
        pythoncom.CoInitialize()
        self.prog_id = prog_id
        self.app = None
        try:
            # DispatchEx：始终新建独立实例，不抢占用户已打开的 Word 窗口
            self.app = win32com.client.DispatchEx(prog_id)
        except Exception as e:
            raise WordEngineError(
                "无法启动引擎 %s，请确认已正确安装。\n(%s)" % (prog_id, e))
        self.app.Visible = visible
        self.app.DisplayAlerts = False        # 抑制“文件被占用”等对话框
        self.app.AutomationSecurity = 3       # msoAutomationSecurityForceDisable，禁用宏

    # ------------------------------------------------------------------
    def version(self):
        try:
            return "%s (Build %s)" % (self.app.Version, self.app.Build)
        except Exception:
            return "版本未知"

    def close(self):
        try:
            if self.app is not None:
                self.app.Quit(SaveChanges=0)  # wdDoNotSaveChanges
        except Exception:
            pass
        self.app = None
        # 释放 COM 引用并强制回收，留出时间让引擎完成退出，
        # 避免进程先于 Quit 完成而退出导致引擎进程残留
        import gc
        gc.collect()
        time.sleep(1.0)

    # ------------------------------------------------------------------
    def _open(self, path, read_only=True):
        if not os.path.isfile(path):
            raise WordEngineError("文件不存在：%s" % path)
        try:
            return self.app.Documents.Open(
                FileName=path,
                ConfirmConversions=False,
                ReadOnly=read_only,
                AddToRecentFiles=False,
                Visible=False,
            )
        except Exception as e:
            raise WordEngineError(
                "打开失败：%s\n(%s)\n提示：如果在 Word 中能直接打开该文件，"
                "请先用 Word 打开并另存为 .docx 后重试；"
                "若 Word 中也打不开，则文件本身已损坏。"
                % (os.path.basename(path), e))

    def _insert_all(self, files):
        """把 files 依次拼进同一个文档，每份文档独立成节、从新页开始。

        以第一个文档为基底打开；后续每份文档先插入“下一页分节符”，
        再插入内容，最后把该节的页面设置改写为源文档的设置，
        因此每份文档的纸张大小、方向、页边距都会保留，
        且每份文档都从新的一页开始（按页合并，而非内容流式拼接）。
        注意：后台（不可见）模式下 Selection 不可用，统一用 Range 操作。
        """
        base = self._open(files[0], read_only=True)
        try:
            for path in files[1:]:
                props = self._read_file_page_setup(path)
                # 1) 插入“下一页分节符”，让前面的内容自成一节
                self._insert_at_end(base, WD_SECTION_NEXT_PAGE)
                # 2) 插入后续文档的内容
                self._insert_file_at_end(base, path)
                # 3) 把最后一节的页面设置改成源文档的
                self._apply_page_setup(base.Sections(base.Sections.Count), props)
        except Exception:
            try:
                base.Close(SaveChanges=0)
            except Exception:
                pass
            raise
        return base

    def _read_file_page_setup(self, path):
        src = self._open(path, read_only=True)
        try:
            return self._read_page_setup(src)
        finally:
            try:
                src.Close(SaveChanges=0)
            except Exception:
                pass

    # 需要保留的页面设置项（Orientation 先应用，避免宽高被引擎自动互换）
    _PAGE_SETUP_PROPS = (
        "Orientation",
        "PageWidth", "PageHeight",
        "TopMargin", "BottomMargin", "LeftMargin", "RightMargin",
        "HeaderDistance", "FooterDistance",
        "DifferentFirstPageHeaderFooter", "MirrorMargins",
        "VerticalAlignment",
    )

    def _read_page_setup(self, doc):
        ps = doc.PageSetup
        out = {}
        for name in self._PAGE_SETUP_PROPS:
            try:
                out[name] = getattr(ps, name)
            except Exception:
                pass
        return out

    def _apply_page_setup(self, section, props):
        ps = section.PageSetup
        for name, val in props.items():
            try:
                setattr(ps, name, val)
            except Exception:
                pass

    def _end_range(self, doc):
        """文档末尾（最后一个段落标记之前）的零长度范围。"""
        pos = doc.Content.End - 1
        if pos < 0:
            pos = 0
        return doc.Range(Start=pos, End=pos)

    def _insert_at_end(self, doc, brk):
        self._end_range(doc).InsertBreak(Type=brk)

    def _insert_file_at_end(self, doc, path):
        self._end_range(doc).InsertFile(FileName=path)

    # ------------------------------------------------------------------
    def merge(self, files, out_docx):
        """按页合并多个 Word 文档为一个 .docx，保留各自页面设置。"""
        if not files:
            raise WordEngineError("没有待合并的文件")
        base = self._insert_all(files)
        try:
            out_dir = os.path.dirname(os.path.abspath(out_docx))
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
            base.SaveAs2(FileName=out_docx, FileFormat=WD_FORMAT_DOCX)
        finally:
            try:
                base.Close(SaveChanges=0)
            except Exception:
                pass
        if not os.path.isfile(out_docx):
            raise WordEngineError("合并文件未生成：%s" % out_docx)
        return out_docx

    def merge_and_export(self, files, out_pdf):
        """按页合并多个 Word 文档并直接导出 PDF（不生成中间 docx）。"""
        if not files:
            raise WordEngineError("没有待合并的文件")
        base = self._insert_all(files)
        try:
            self._export(base, out_pdf)
        finally:
            try:
                base.Close(SaveChanges=0)
            except Exception:
                pass
        return out_pdf

    def convert_to_pdf(self, src, out_pdf):
        """把单个 Word 文档转换/导出为 PDF。"""
        doc = self._open(src, read_only=True)
        try:
            self._export(doc, out_pdf)
        finally:
            try:
                doc.Close(SaveChanges=0)
            except Exception:
                pass
        return out_pdf

    def _export(self, doc, out_pdf):
        out_pdf = os.path.abspath(out_pdf)
        out_dir = os.path.dirname(out_pdf)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        try:
            doc.ExportAsFixedFormat(
                OutputFileName=out_pdf,
                ExportFormat=WD_EXPORT_PDF,
                OpenAfterExport=False,
                OptimizeFor=WD_EXPORT_OPT_PRINT,
                Range=WD_EXPORT_ALL,
                Item=WD_EXPORT_DOC_CONTENT,
                CreateBookmarks=WD_EXPORT_HEADING_BOOKMARKS,
                DocStructureTags=True,
                BitmapMissingFonts=True,
                UseISO19005_1=False,
            )
        except Exception as e:
            raise WordEngineError("导出 PDF 失败：%s\n(%s)"
                                 % (os.path.basename(out_pdf), e))
        if not os.path.isfile(out_pdf) or os.path.getsize(out_pdf) == 0:
            raise WordEngineError("PDF 未生成或为空：%s" % os.path.basename(out_pdf))
        return out_pdf

    # ------------------------------------------------------------------
    def pdf_page_count(self, pdf_path):
        """用引擎打开导出的 PDF，读取页数（验证用）。"""
        doc = self._open(pdf_path, read_only=True)
        try:
            return int(doc.ComputeStatistics(WD_STAT_PAGES))
        finally:
            try:
                doc.Close(SaveChanges=0)
            except Exception:
                pass

    def pdf_text_sample(self, pdf_path, limit=120):
        """抽取 PDF 文本片段（验证中文等内容是否完整渲染）。"""
        doc = self._open(pdf_path, read_only=True)
        try:
            text = (doc.Content.Text or "").strip()
            return text[:limit]
        finally:
            try:
                doc.Close(SaveChanges=0)
            except Exception:
                pass


class EnginePool:
    """引擎实例池：按 ProgID 常驻复用，探活自动重建。

    必须在唯一的工作线程内使用（COM 线程绑定）。
    """

    def __init__(self):
        self._engines = {}

    def get(self, prog_id):
        eng = self._engines.get(prog_id)
        if eng is not None:
            try:
                eng.version()  # 探活：引擎进程是否还在
                return eng
            except Exception:
                eng.close()
        eng = WordComEngine(prog_id)
        self._engines[prog_id] = eng
        return eng

    def close_all(self):
        for eng in list(self._engines.values()):
            try:
                eng.close()
            except Exception:
                pass
        self._engines.clear()


def detect_engines():
    """探测本机可用的渲染引擎。必须在工作线程内调用。

    返回 [{id, name, version}]，id 即 ProgID。
    """
    found = []
    seen_names = set()
    for prog_id, name in ENGINE_CANDIDATES:
        try:
            app = win32com.client.DispatchEx(prog_id)
            app.Visible = False
            app.DisplayAlerts = False
            app.AutomationSecurity = 3
            version = app.Version
            app.Quit(SaveChanges=0)
        except Exception:
            continue
        label = name if name not in seen_names else name + "（兼容模式）"
        seen_names.add(name)
        found.append({"id": prog_id, "name": label, "version": str(version)})
    return found
