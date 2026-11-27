# -*- coding: utf-8 -*-
"""PDF 无损合并（pypdf）：按页拼接，保留每份 PDF 的原始内容与版面。

不经过 Word 引擎（Word 打开 PDF 会重新排版、损失保真度），
这里做的是字节级的页面树拼接，并为每个源文件添加书签便于导航。
"""
import os
import shutil


class PdfMergeError(Exception):
    """PDF 合并失败（带中文原因）。"""


PDF_EXTS = {".pdf"}


def is_pdf_name(name):
    return os.path.splitext(name)[1].lower() in PDF_EXTS


# ----------------------------------------------------------------------
# 打印区分点：合并后按"第几个源文件"在页面角落打极小的黑点。
# 打印时统一按 A4 竖版出纸，所以：
#   1) 页面带 /Rotate 时先按视觉方向归正；
#   2) 横向页面先转成竖版（方向可选），保证点位落在纸上的同一个位置；
#   3) 点距纸边可调（默认 6mm，避开打印机 4~5mm 不可打印区）。
# 点大小可调：默认 0.085mm（600dpi 下 2×2 像素）；毫米数直接决定物理大小。
# 奇数文件 1 点；偶数文件 3 点（漏印 1 个还剩 2 个，不会和奇数混淆）。
# ----------------------------------------------------------------------
MM_TO_PT = 72.0 / 25.4          # 1mm = 2.8346pt
DOT_SIZE_MM_DEFAULT = 0.085     # ≈ 2×2 像素 @600dpi
DOT_SIZE_MM_MIN = 0.03
DOT_SIZE_MM_MAX = 1.0
DOT_INSET_MM_DEFAULT = 6.0      # 距纸张边缘，默认 6mm
DOT_INSET_MM_MIN = 2.0
DOT_INSET_MM_MAX = 40.0
DOT_GAP_RATIO = 1.5             # 点间距 = 点大小 × 1.5
MARK_CORNERS = ("bl", "br", "tl", "tr")
LANDSCAPE_DIRECTIONS = ("ccw", "cw")   # 横向页转竖版：逆时针 / 顺时针
# 打点规则：
#   odd1_even0（默认）：奇数文件 1 点、偶数文件完全不打点（保持原样）
#   odd1_even3：奇数文件 1 点、偶数文件 3 点（漏印 1 个还剩 2 个）
MARK_SCHEMES = ("odd1_even0", "odd1_even3")
MARK_SCHEME_DEFAULT = MARK_SCHEMES[0]


def dot_count_for_file(index, scheme=MARK_SCHEME_DEFAULT):
    """第 index 个源文件（从 0 开始）要打几个点。

    odd1_even0（默认）：奇数文件 1 点、偶数文件 0 点（不打点）；
    odd1_even3：奇数文件 1 点、偶数文件 3 点。
    """
    if index % 2 == 0:
        return 1
    return 3 if scheme == "odd1_even3" else 0


def _marks_content(count, left, bottom, width, height, corner, size_pt, inset_pt):
    """生成一小段 PDF 内容流：在可见区域指定角落画 count 个实心小黑方块。

    left/bottom/width/height 是页面可见区域（CropBox 优先）在页面坐标系里的值；
    调用前页面旋转已经被归一化（/Rotate = 0, 横版已转竖版），
    所以右下角就是纸张的右下角。inset_pt 是点距纸张边缘的距离。
    """
    if corner not in MARK_CORNERS:
        corner = "bl"
    gap = size_pt * DOT_GAP_RATIO
    total_w = count * size_pt + (count - 1) * gap
    # 边距过大时收敛到页面内，避免点跑到纸外
    max_inset = max(0.0, (width - total_w) / 2.0 - 1.0)
    inset = min(inset_pt, max_inset)
    if corner in ("bl", "br"):
        y = bottom + inset
    else:  # 顶部
        y = bottom + height - inset - size_pt
    x = left + inset if corner in ("bl", "tl") \
        else left + width - inset - total_w
    parts = [b"q", b"0 0 0 rg"]
    for i in range(count):
        parts.append(b"%.4f %.4f %.4f %.4f re" % (
            x + i * (size_pt + gap), y, size_pt, size_pt))
    parts.append(b"f")
    parts.append(b"Q")
    return b"\n".join(parts) + b"\n"


def _visible_box(page):
    """页面可见区域（CropBox 优先，退回 MediaBox）：(left, bottom, width, height)。"""
    box = None
    try:
        box = page.cropbox
        if box is None or float(box.width) <= 0 or float(box.height) <= 0:
            box = None
    except Exception:
        box = None
    if box is None:
        box = page.mediabox
    left = float(box.left)
    bottom = float(box.bottom)
    width = float(box.right) - left
    height = float(box.top) - bottom
    if width <= 0 or height <= 0:
        left, bottom = 0.0, 0.0
        width = float(page.mediabox.width) or 595.28
        height = float(page.mediabox.height) or 841.89
    return left, bottom, width, height


def _append_content(writer, page, data):
    """把一小段内容流追加到页面末尾（不改动原有内容）。"""
    from pypdf.generic import ArrayObject, DecodedStreamObject, NameObject

    stream = DecodedStreamObject()
    stream.set_data(data)
    obj = writer._add_object(stream)   # pypdf 公共 API 未提供，用它挂到 writer 上
    existing = page.get("/Contents")
    if existing is None:
        page[NameObject("/Contents")] = ArrayObject([obj])
        return
    resolved = existing.get_object() if hasattr(existing, "get_object") else existing
    if isinstance(resolved, ArrayObject):
        contents = ArrayObject(list(resolved))
    else:
        contents = ArrayObject([existing])
    contents.append(obj)
    page[NameObject("/Contents")] = contents


def _apply_marks(writer, ranges, marks):
    """按源文件序号给每页打点。

    ranges: [(源文件序号, 起始页, 结束页)]，页号从 0 开始、右开区间。
    marks: {"corner": "br", "size_mm": 0.085, "inset_mm": 6,
            "landscape": "ccw", "scheme": "odd1_even0"}
    """
    corner = marks.get("corner") or "bl"
    scheme = marks.get("scheme") or MARK_SCHEME_DEFAULT
    if scheme not in MARK_SCHEMES:
        scheme = MARK_SCHEME_DEFAULT
    try:
        size_mm = float(marks.get("size_mm"))
    except (TypeError, ValueError):
        size_mm = DOT_SIZE_MM_DEFAULT
    size_mm = max(DOT_SIZE_MM_MIN, min(DOT_SIZE_MM_MAX, size_mm))
    size_pt = size_mm * MM_TO_PT
    try:
        inset_mm = float(marks.get("inset_mm"))
    except (TypeError, ValueError):
        inset_mm = DOT_INSET_MM_DEFAULT
    inset_mm = max(DOT_INSET_MM_MIN, min(DOT_INSET_MM_MAX, inset_mm))
    inset_pt = inset_mm * MM_TO_PT
    landscape = marks.get("landscape") or "ccw"
    if landscape not in LANDSCAPE_DIRECTIONS:
        landscape = "ccw"

    for index, start, end in ranges:
        count = dot_count_for_file(index, scheme)
        if count <= 0:
            # 偶数文件且规则为“不打点”：整段页面保持原样，不加内容、不转方向
            continue
        for i in range(start, end):
            page = writer.pages[i]
            # 1) 页面带 /Rotate（扫描件、部分手机扫描 App 很常见）时，
            #    先把旋转烘进内容、把 /Rotate 归零，点位才跟着视觉方向走。
            try:
                if int(page.rotation or 0) % 360:
                    page.transfer_rotation_to_content()
            except Exception:
                pass
            # 2) 打印统一按竖版出纸：横向页转成竖版，这样点落在纸上的同一位置。
            left, bottom, width, height = _visible_box(page)
            if width > height + 1:
                try:
                    # /Rotate 270 = 逆时针转 90°；/Rotate 90 = 顺时针转 90°
                    page.rotate(270 if landscape == "ccw" else 90)
                    page.transfer_rotation_to_content()
                    left, bottom, width, height = _visible_box(page)
                except Exception:
                    pass
            _append_content(writer, page,
                            _marks_content(count, left, bottom, width, height,
                                           corner, size_pt, inset_pt))


def merge_pdfs(items, out_path, marks=None):
    """按顺序合并多个 PDF。

    items: [{"path": 本地路径, "name": 原始文件名}]，按队列顺序合并，
           每个源文件在成品中生成一个同名书签。
    marks: {"enabled": True, "corner": "br", "size_mm": 0.085,
            "inset_mm": 6.0, "landscape": "ccw",
            "scheme": "odd1_even0"} 时，按源文件序号在每页角落打小点：
           odd1_even0（默认）= 奇数文件 1 点、偶数文件不打点（保持原样）；
           odd1_even3 = 奇数文件 1 点、偶数文件 3 点。
    """
    if not items:
        raise PdfMergeError("没有待合并的 PDF")
    try:
        from pypdf import PdfWriter
    except ImportError as e:
        raise PdfMergeError("缺少 pypdf 组件（pip install pypdf）：%s" % e)

    out_path = os.path.abspath(out_path)
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    writer = PdfWriter()
    ranges = []
    try:
        for index, it in enumerate(items):
            path = it["path"]
            if not os.path.isfile(path):
                raise PdfMergeError("文件不存在：%s" % it.get("name", path))
            bookmark = os.path.splitext(it.get("name") or
                                        os.path.basename(path))[0]
            start = len(writer.pages)
            try:
                writer.append(path, outline_item=bookmark)
            except TypeError:
                # 兼容不支持 outline_item 的旧版 pypdf
                writer.append(path)
            ranges.append((index, start, len(writer.pages)))
        if marks and marks.get("enabled"):
            _apply_marks(writer, ranges, marks)
    except PdfMergeError:
        raise
    except Exception as e:
        raise PdfMergeError("合并 PDF 失败：%s" % e)

    try:
        with open(out_path, "wb") as f:
            writer.write(f)
    except Exception as e:
        raise PdfMergeError("写入 PDF 失败：%s" % e)
    if not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
        raise PdfMergeError("合并后的 PDF 未生成")
    return out_path


def pdf_page_count(path):
    """读取 PDF 页数（验证用），失败返回 None。"""
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages)
    except Exception:
        return None


def copy_pdf(src, dst):
    """单文件“转换”（PDF → PDF 实为拷贝到输出目录）。"""
    dst = os.path.abspath(dst)
    out_dir = os.path.dirname(dst)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    shutil.copy2(src, dst)
    if not os.path.isfile(dst) or os.path.getsize(dst) == 0:
        raise PdfMergeError("拷贝 PDF 失败：%s" % os.path.basename(dst))
    return dst
