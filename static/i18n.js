/* Word PDF 转换器 · 多语言层
 * 设计：以简体中文原文为键；渲染后由 DOM 适配层翻译文本节点与 title/placeholder。
 * 支持 zh-CN / zh-TW / en / ja / ko / es；缺失词条回退英文 → 中文。
 * 无外部依赖，纯静态文件，由本地服务在 /i18n.js 提供。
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

  var EN = {
    'Word PDF转换器': 'Word PDF Converter',
    '渲染引擎': 'Engine',
    '检测中…': 'Detecting…',
    '将 Word / PDF 文件拖放到此处': 'Drop Word / PDF files here',
    '或 点击选择文件 · 支持 .doc / .docx / .docm / .rtf / .txt / .pdf': 'or click to choose files · supports .doc / .docx / .docm / .rtf / .txt / .pdf',
    '队列为空 · 拖入文件后可拖动卡片调整合并顺序': 'Queue is empty · drop files, then drag cards to reorder',
    '输出目录': 'Output folder',
    '浏览…': 'Browse…',
    '应用': 'Apply',
    '默认': 'Default',
    '合并为一份': 'Merge into one file',
    '清空队列': 'Clear queue',
    '名称': 'Name',
    '类型': 'Type',
    'DOCX（仅合并）': 'DOCX (merge only)',
    'PDF（合并后转换）': 'PDF (convert after merge)',
    '区分点': 'Page dots',
    '规则': 'Rule',
    '奇数 1 点 · 偶数不标记': 'Odd: 1 dot · Even: none',
    '奇数 1 点 · 偶数 3 点': 'Odd: 1 dot · Even: 3 dots',
    '左下角': 'Bottom-left',
    '右下角': 'Bottom-right',
    '左上角': 'Top-left',
    '右上角': 'Top-right',
    '大小': 'Size',
    '0.085mm（2像素）': '0.085mm (2px)',
    '0.13mm（3像素）': '0.13mm (3px)',
    '0.17mm（4像素）': '0.17mm (4px)',
    '0.25mm（6像素）': '0.25mm (6px)',
    '0.34mm（8像素）': '0.34mm (8px)',
    '边距': 'Inset',
    '横向页': 'Landscape',
    '逆时针转竖版': 'Rotate CCW to portrait',
    '顺时针转竖版': 'Rotate CW to portrait',
    '合并为 PDF': 'Merge to PDF',
    '正在检查安装状态…': 'Checking install status…',
    '一键安装': 'Install',
    '一键卸载': 'Uninstall',
    '转换完成 · 文件已暂存': 'Done · files staged',
    '全部下载': 'Download all',
    '打开输出文件夹': 'Open output folder',
    'Word 渲染由本机引擎完成 · PDF 合并不经引擎、无损按页拼接 · 转换完成后先暂存，点击“下载”才保存到上方目录（默认下载文件夹）· v3.5':
      'Rendering is done by the local Word engine · PDF merges are lossless page-by-page without the engine · results are staged first; click “Download” to save into the output folder (Downloads by default) · v3.5',
    '默认：下载文件夹': 'Default: Downloads folder',
    '打开文件管理器选择文件夹': 'Open the file picker to choose a folder',
    '恢复默认（下载文件夹）': 'Reset to default (Downloads)',
    '取消勾选则队列中每个文件单独转为 PDF': 'Uncheck to convert every file separately',
    '移除队列中全部文件': 'Remove all files from the queue',
    '移除': 'Remove',
    '留空 = 第一个文件名': 'Leave empty = first file name',
    '合并后按源文件序号在页面角落打小黑点：奇数文件 1 点；偶数文件按「规则」决定打 3 点或不打点。仅“合并为 PDF”时生效。':
      'After merging, prints a small dot in a page corner by source index: odd files get 1 dot; even files get 3 dots or none per “Rule”. Only applies to “Merge to PDF”.',
    '打点规则：奇数文件恒为 1 点；偶数文件可打 3 点（防漏印）或者完全不打点': 'Dot rule: odd files always 1 dot; even files get 3 dots (print-loss guard) or none',
    '区分点所在角落（按竖版纸张）': 'Corner of the dot (portrait page)',
    '点的物理大小（毫米）。600dpi 下 0.085mm≈2×2 像素，0.13mm≈3×3，0.17mm≈4×4，0.25mm≈6×6，0.34mm≈8×8':
      'Physical dot size (mm). At 600dpi: 0.085mm≈2×2px, 0.13mm≈3×3, 0.17mm≈4×4, 0.25mm≈6×6, 0.34mm≈8×8',
    '区分点距纸张边缘的距离（毫米）。太靠近纸边可能落入打印机不可打印区，默认 6mm': 'Distance from the page edge (mm). Too close may fall in the printer’s non-printable area; default 6mm',
    '横向页面转成竖版的方向（打印统一按 A4 竖版出纸，点位固定在纸上的同一位置）': 'Rotation direction for landscape pages (printed A4 portrait; dots stay at the same spot on paper)',
    '创建桌面与开始菜单快捷方式，并登记到「控制面板 → 程序和功能」': 'Create Desktop and Start Menu shortcuts and register in Control Panel → Programs and Features',
    '删除快捷方式、系统登记项与配置缓存': 'Delete shortcuts, registry entry and cached config',

    '未检测到可用引擎': 'No rendering engine detected',
    '引擎检测失败': 'Engine detection failed',
    '队列中包含 PDF，输出类型已切换为 PDF': 'The queue contains a PDF; output type switched to PDF',
    '合并为 DOCX': 'Merge to DOCX',
    '全部转为 PDF': 'Convert all to PDF',
    '全部转出 PDF（拷贝）': 'Export all as PDF (copy)',
    '请先添加文件': 'Please add files first',
    '任务已提交，正在启动引擎…': 'Task submitted, starting engine…',
    '任务提交失败': 'Failed to submit task',
    '完成': 'Done',
    '处理失败': 'Processing failed',
    '下载': 'Download',
    '下载失败': 'Download failed',
    '保存中…': 'Saving…',
    '已下载': 'Downloaded',
    '已全部下载': 'All downloaded',
    '下载完成': 'Download complete',
    '全部文件已保存到输出目录': 'All files saved to the output folder',
    '队列已清空': 'Queue cleared',
    '输出目录已更新': 'Output folder updated',
    '已恢复默认（下载文件夹）': 'Reset to default (Downloads folder)',
    '设置失败': 'Failed to save settings',
    '请在弹出的对话框中选择文件夹…': 'Choose a folder in the dialog…',
    '打开对话框失败，请手动输入路径': 'Could not open the dialog; please type the path manually',
    '桌面快捷方式': 'Desktop shortcut',
    '开始菜单': 'Start menu',
    '系统登记': 'Registry entry',
    '未安装': 'Not installed',
    '安装状态未知': 'Install status unknown',
    '正在安装…': 'Installing…',
    '安装完成': 'Installed',
    '安装未完全成功，请查看日志': 'Install partially failed — see the log',
    '安装失败': 'Install failed',
    '正在卸载…': 'Uninstalling…',
    '已卸载': 'Uninstalled',
    '卸载未完全成功，请查看日志': 'Uninstall partially failed — see the log',
    '卸载失败': 'Uninstall failed',

    '上传失败：{x}': 'Upload failed: {x}',
    '任务提交失败：{x}': 'Task submission failed: {x}',
    '失败：{x}': 'Failed: {x}',
    '安装失败：{x}': 'Install failed: {x}',
    '卸载失败：{x}': 'Uninstall failed: {x}',
    '下载失败：{x}': 'Download failed: {x}',
    '✓ 已保存：{x}': '✓ Saved: {x}',
    '已安装 · {x}': 'Installed · {x}'
  };

  var JA = {
    'Word PDF转换器': 'Word PDF 変換',
    '渲染引擎': 'エンジン',
    '检测中…': '検出中…',
    '将 Word / PDF 文件拖放到此处': 'Word / PDF ファイルをここにドロップ',
    '或 点击选择文件 · 支持 .doc / .docx / .docm / .rtf / .txt / .pdf': 'またはクリックして選択 · 対応: .doc / .docx / .docm / .rtf / .txt / .pdf',
    '队列为空 · 拖入文件后可拖动卡片调整合并顺序': 'キューは空です · ファイルを追加し、カードをドラッグして順序を調整できます',
    '输出目录': '出力先',
    '浏览…': '参照…',
    '应用': '適用',
    '默认': '既定',
    '合并为一份': '1 つに結合',
    '清空队列': 'キューをクリア',
    '名称': '名前',
    '类型': '種類',
    'DOCX（仅合并）': 'DOCX（結合のみ）',
    'PDF（合并后转换）': 'PDF（結合後に変換）',
    '区分点': '区別ドット',
    '规则': 'ルール',
    '奇数 1 点 · 偶数不标记': '奇数 1 点 · 偶数なし',
    '奇数 1 点 · 偶数 3 点': '奇数 1 点 · 偶数 3 点',
    '左下角': '左下',
    '右下角': '右下',
    '左上角': '左上',
    '右上角': '右上',
    '大小': 'サイズ',
    '0.085mm（2像素）': '0.085mm（2 px）',
    '0.13mm（3像素）': '0.13mm（3 px）',
    '0.17mm（4像素）': '0.17mm（4 px）',
    '0.25mm（6像素）': '0.25mm（6 px）',
    '0.34mm（8像素）': '0.34mm（8 px）',
    '边距': '余白',
    '横向页': '横向きページ',
    '逆时针转竖版': '反時計回りに縦向きへ',
    '顺时针转竖版': '時計回りに縦向きへ',
    '合并为 PDF': 'PDF に結合',
    '正在检查安装状态…': 'インストール状態を確認中…',
    '一键安装': 'インストール',
    '一键卸载': 'アンインストール',
    '转换完成 · 文件已暂存': '完了 · ファイルを一時保存',
    '全部下载': 'すべてダウンロード',
    '打开输出文件夹': '出力フォルダーを開く',
    'Word 渲染由本机引擎完成 · PDF 合并不经引擎、无损按页拼接 · 转换完成后先暂存，点击“下载”才保存到上方目录（默认下载文件夹）· v3.5':
      'Word の描画は本機エンジンで実行 · PDF の結合はエンジン不要のロスレス結合 · 結果は一時保存され、「ダウンロード」で出力先（既定はダウンロード）へ保存されます · v3.5',
    '默认：下载文件夹': '既定：ダウンロードフォルダー',
    '打开文件管理器选择文件夹': 'フォルダー選択を開く',
    '恢复默认（下载文件夹）': '既定（ダウンロード）に戻す',
    '取消勾选则队列中每个文件单独转为 PDF': 'チェックを外すとファイルごとに個別に PDF 化',
    '移除队列中全部文件': 'キューのファイルをすべて削除',
    '移除': '削除',
    '留空 = 第一个文件名': '空欄 = 最初のファイル名',
    '合并后按源文件序号在页面角落打小黑点：奇数文件 1 点；偶数文件按「规则」决定打 3 点或不打点。仅“合并为 PDF”时生效。':
      '結合後、元ファイル順にページ隅へ小さな点を打ちます：奇数は 1 点、偶数は「ルール」により 3 点またはなし。「PDF に結合」時のみ有効。',
    '打点规则：奇数文件恒为 1 点；偶数文件可打 3 点（防漏印）或者完全不打点': 'ドット規則：奇数は常に 1 点、偶数は 3 点（印刷漏れ防止）またはなし',
    '区分点所在角落（按竖版纸张）': 'ドットの位置（縦向き用紙基準）',
    '点的物理大小（毫米）。600dpi 下 0.085mm≈2×2 像素，0.13mm≈3×3，0.17mm≈4×4，0.25mm≈6×6，0.34mm≈8×8':
      'ドットの実寸（mm）。600dpi で 0.085mm≈2×2px、0.13mm≈3×3、0.17mm≈4×4、0.25mm≈6×6、0.34mm≈8×8',
    '区分点距纸张边缘的距离（毫米）。太靠近纸边可能落入打印机不可打印区，默认 6mm': '用紙端からの距離（mm）。近すぎると印刷不可領域に入る可能性。既定 6mm',
    '横向页面转成竖版的方向（打印统一按 A4 竖版出纸，点位固定在纸上的同一位置）': '横向きページを縦向きにする回転方向（A4 縦で印刷、ドット位置は用紙上で固定）',
    '创建桌面与开始菜单快捷方式，并登记到「控制面板 → 程序和功能」': 'デスクトップとスタートメニューにショートカットを作成し、アンインストール一覧に登録',
    '删除快捷方式、系统登记项与配置缓存': 'ショートカット・登録情報・設定キャッシュを削除',

    '未检测到可用引擎': '利用可能なエンジンがありません',
    '引擎检测失败': 'エンジン検出に失敗',
    '队列中包含 PDF，输出类型已切换为 PDF': 'キューに PDF があるため出力種類を PDF に切り替えました',
    '合并为 DOCX': 'DOCX に結合',
    '全部转为 PDF': 'すべて PDF に変換',
    '全部转出 PDF（拷贝）': 'すべて PDF として出力（コピー）',
    '请先添加文件': '先にファイルを追加してください',
    '任务已提交，正在启动引擎…': '送信しました。エンジンを起動中…',
    '任务提交失败': '送信に失敗',
    '完成': '完了',
    '处理失败': '処理に失敗',
    '下载': 'ダウンロード',
    '下载失败': 'ダウンロード失敗',
    '保存中…': '保存中…',
    '已下载': 'ダウンロード済み',
    '已全部下载': 'すべてダウンロード済み',
    '下载完成': 'ダウンロード完了',
    '全部文件已保存到输出目录': 'すべてのファイルを出力先に保存しました',
    '队列已清空': 'キューを空にしました',
    '输出目录已更新': '出力先を更新しました',
    '已恢复默认（下载文件夹）': '既定（ダウンロード）に戻しました',
    '设置失败': '設定の保存に失敗',
    '请在弹出的对话框中选择文件夹…': '開いたダイアログでフォルダーを選択してください…',
    '打开对话框失败，请手动输入路径': 'ダイアログを開けません。手動でパスを入力してください',
    '桌面快捷方式': 'デスクトップ',
    '开始菜单': 'スタートメニュー',
    '系统登记': 'レジストリ',
    '未安装': '未インストール',
    '安装状态未知': 'インストール状態不明',
    '正在安装…': 'インストール中…',
    '安装完成': 'インストール完了',
    '安装未完全成功，请查看日志': 'インストールが一部失敗しました。ログを確認してください',
    '安装失败': 'インストール失敗',
    '正在卸载…': 'アンインストール中…',
    '已卸载': 'アンインストール済み',
    '卸载未完全成功，请查看日志': 'アンインストールが一部失敗しました。ログを確認してください',
    '卸载失败': 'アンインストール失敗',

    '上传失败：{x}': 'アップロード失敗：{x}',
    '任务提交失败：{x}': '送信失敗：{x}',
    '失败：{x}': '失敗：{x}',
    '安装失败：{x}': 'インストール失敗：{x}',
    '卸载失败：{x}': 'アンインストール失敗：{x}',
    '下载失败：{x}': 'ダウンロード失敗：{x}',
    '✓ 已保存：{x}': '✓ 保存済み：{x}',
    '已安装 · {x}': 'インストール済み · {x}'
  };

  var KO = {
    'Word PDF转换器': 'Word PDF 변환기',
    '渲染引擎': '엔진',
    '检测中…': '감지 중…',
    '将 Word / PDF 文件拖放到此处': 'Word / PDF 파일을 여기로 끌어다 놓으세요',
    '或 点击选择文件 · 支持 .doc / .docx / .docm / .rtf / .txt / .pdf': '또는 클릭하여 선택 · 지원: .doc / .docx / .docm / .rtf / .txt / .pdf',
    '队列为空 · 拖入文件后可拖动卡片调整合并顺序': '대기열이 비었습니다 · 파일을 추가한 뒤 카드를 끌어 순서를 조정하세요',
    '输出目录': '출력 폴더',
    '浏览…': '찾아보기…',
    '应用': '적용',
    '默认': '기본',
    '合并为一份': '하나로 병합',
    '清空队列': '대기열 비우기',
    '名称': '이름',
    '类型': '유형',
    'DOCX（仅合并）': 'DOCX (병합만)',
    'PDF（合并后转换）': 'PDF (병합 후 변환)',
    '区分点': '구분 점',
    '规则': '규칙',
    '奇数 1 点 · 偶数不标记': '홀수 1점 · 짝수 없음',
    '奇数 1 点 · 偶数 3 点': '홀수 1점 · 짝수 3점',
    '左下角': '왼쪽 아래',
    '右下角': '오른쪽 아래',
    '左上角': '왼쪽 위',
    '右上角': '오른쪽 위',
    '大小': '크기',
    '0.085mm（2像素）': '0.085mm (2px)',
    '0.13mm（3像素）': '0.13mm (3px)',
    '0.17mm（4像素）': '0.17mm (4px)',
    '0.25mm（6像素）': '0.25mm (6px)',
    '0.34mm（8像素）': '0.34mm (8px)',
    '边距': '여백',
    '横向页': '가로 페이지',
    '逆时针转竖版': '반시계 방향 세로 회전',
    '顺时针转竖版': '시계 방향 세로 회전',
    '合并为 PDF': 'PDF로 병합',
    '正在检查安装状态…': '설치 상태 확인 중…',
    '一键安装': '설치',
    '一键卸载': '제거',
    '转换完成 · 文件已暂存': '완료 · 파일이 임시 보관됨',
    '全部下载': '모두 다운로드',
    '打开输出文件夹': '출력 폴더 열기',
    'Word 渲染由本机引擎完成 · PDF 合并不经引擎、无损按页拼接 · 转换完成后先暂存，点击“下载”才保存到上方目录（默认下载文件夹）· v3.5':
      'Word 렌더링은 로컬 엔진에서 처리 · PDF 병합은 엔진 없이 무손실 페이지 병합 · 결과는 먼저 임시 보관되며 “다운로드”를 눌러야 위 출력 폴더(기본: 다운로드)에 저장됩니다 · v3.5',
    '默认：下载文件夹': '기본: 다운로드 폴더',
    '打开文件管理器选择文件夹': '파일 선택기로 폴더 열기',
    '恢复默认（下载文件夹）': '기본값(다운로드)으로 복원',
    '取消勾选则队列中每个文件单独转为 PDF': '체크 해제 시 각 파일을 따로 PDF로 변환',
    '移除队列中全部文件': '대기열의 모든 파일 제거',
    '移除': '제거',
    '留空 = 第一个文件名': '비워 두면 첫 파일 이름',
    '合并后按源文件序号在页面角落打小黑点：奇数文件 1 点；偶数文件按「规则」决定打 3 点或不打点。仅“合并为 PDF”时生效。':
      '병합 후 원본 파일 순번대로 페이지 모서리에 작은 점을 찍습니다: 홀수 파일 1점, 짝수 파일은 「규칙」에 따라 3점 또는 없음. “PDF로 병합”에서만 적용.',
    '打点规则：奇数文件恒为 1 点；偶数文件可打 3 点（防漏印）或者完全不打点': '점 규칙: 홀수 파일은 항상 1점, 짝수 파일은 3점(인쇄 누락 방지) 또는 없음',
    '区分点所在角落（按竖版纸张）': '점 위치 모서리 (세로 용지 기준)',
    '点的物理大小（毫米）。600dpi 下 0.085mm≈2×2 像素，0.13mm≈3×3，0.17mm≈4×4，0.25mm≈6×6，0.34mm≈8×8':
      '점의 실제 크기(mm). 600dpi에서 0.085mm≈2×2px, 0.13mm≈3×3, 0.17mm≈4×4, 0.25mm≈6×6, 0.34mm≈8×8',
    '区分点距纸张边缘的距离（毫米）。太靠近纸边可能落入打印机不可打印区，默认 6mm': '용지 가장자리에서의 거리(mm). 너무 가까우면 인쇄 불가 영역에 들어갈 수 있음. 기본 6mm',
    '横向页面转成竖版的方向（打印统一按 A4 竖版出纸，点位固定在纸上的同一位置）': '가로 페이지를 세로로 회전하는 방향 (A4 세로 인쇄, 점 위치는 용지상 동일)',
    '创建桌面与开始菜单快捷方式，并登记到「控制面板 → 程序和功能」': '바탕화면과 시작 메뉴에 바로 가기를 만들고 프로그램 목록에 등록',
    '删除快捷方式、系统登记项与配置缓存': '바로 가기, 레지스트리 항목, 설정 캐시 삭제',

    '未检测到可用引擎': '사용 가능한 엔진이 없습니다',
    '引擎检测失败': '엔진 감지 실패',
    '队列中包含 PDF，输出类型已切换为 PDF': '대기열에 PDF가 있어 출력 형식을 PDF로 전환했습니다',
    '合并为 DOCX': 'DOCX로 병합',
    '全部转为 PDF': '모두 PDF로 변환',
    '全部转出 PDF（拷贝）': '모두 PDF로 내보내기 (복사)',
    '请先添加文件': '먼저 파일을 추가하세요',
    '任务已提交，正在启动引擎…': '작업이 제출되어 엔진을 시작하는 중…',
    '任务提交失败': '작업 제출 실패',
    '完成': '완료',
    '处理失败': '처리 실패',
    '下载': '다운로드',
    '下载失败': '다운로드 실패',
    '保存中…': '저장 중…',
    '已下载': '다운로드됨',
    '已全部下载': '모두 다운로드됨',
    '下载完成': '다운로드 완료',
    '全部文件已保存到输出目录': '모든 파일을 출력 폴더에 저장했습니다',
    '队列已清空': '대기열을 비웠습니다',
    '输出目录已更新': '출력 폴더를 업데이트했습니다',
    '已恢复默认（下载文件夹）': '기본값(다운로드 폴더)으로 복원했습니다',
    '设置失败': '설정 저장 실패',
    '请在弹出的对话框中选择文件夹…': '열린 대화상자에서 폴더를 선택하세요…',
    '打开对话框失败，请手动输入路径': '대화상자를 열 수 없습니다. 경로를 직접 입력하세요',
    '桌面快捷方式': '바탕화면 바로 가기',
    '开始菜单': '시작 메뉴',
    '系统登记': '레지스트리 항목',
    '未安装': '설치 안 됨',
    '安装状态未知': '설치 상태 알 수 없음',
    '正在安装…': '설치 중…',
    '安装完成': '설치 완료',
    '安装未完全成功，请查看日志': '설치가 일부 실패했습니다. 로그를 확인하세요',
    '安装失败': '설치 실패',
    '正在卸载…': '제거 중…',
    '已卸载': '제거됨',
    '卸载未完全成功，请查看日志': '제거가 일부 실패했습니다. 로그를 확인하세요',
    '卸载失败': '제거 실패',

    '上传失败：{x}': '업로드 실패: {x}',
    '任务提交失败：{x}': '작업 제출 실패: {x}',
    '失败：{x}': '실패: {x}',
    '安装失败：{x}': '설치 실패: {x}',
    '卸载失败：{x}': '제거 실패: {x}',
    '下载失败：{x}': '다운로드 실패: {x}',
    '✓ 已保存：{x}': '✓ 저장됨: {x}',
    '已安装 · {x}': '설치됨 · {x}'
  };

  var ES = {
    'Word PDF转换器': 'Convertidor Word PDF',
    '渲染引擎': 'Motor',
    '检测中…': 'Detectando…',
    '将 Word / PDF 文件拖放到此处': 'Arrastra aquí archivos Word / PDF',
    '或 点击选择文件 · 支持 .doc / .docx / .docm / .rtf / .txt / .pdf': 'o haz clic para elegir archivos · admite .doc / .docx / .docm / .rtf / .txt / .pdf',
    '队列为空 · 拖入文件后可拖动卡片调整合并顺序': 'Cola vacía · suelta archivos y arrastra las tarjetas para reordenar',
    '输出目录': 'Carpeta de salida',
    '浏览…': 'Examinar…',
    '应用': 'Aplicar',
    '默认': 'Predeterminada',
    '合并为一份': 'Combinar en uno',
    '清空队列': 'Vaciar cola',
    '名称': 'Nombre',
    '类型': 'Tipo',
    'DOCX（仅合并）': 'DOCX (solo combinar)',
    'PDF（合并后转换）': 'PDF (convertir tras combinar)',
    '区分点': 'Puntos de página',
    '规则': 'Regla',
    '奇数 1 点 · 偶数不标记': 'Impar: 1 punto · Par: ninguno',
    '奇数 1 点 · 偶数 3 点': 'Impar: 1 punto · Par: 3 puntos',
    '左下角': 'Abajo izquierda',
    '右下角': 'Abajo derecha',
    '左上角': 'Arriba izquierda',
    '右上角': 'Arriba derecha',
    '大小': 'Tamaño',
    '0.085mm（2像素）': '0.085 mm (2 px)',
    '0.13mm（3像素）': '0.13 mm (3 px)',
    '0.17mm（4像素）': '0.17 mm (4 px)',
    '0.25mm（6像素）': '0.25 mm (6 px)',
    '0.34mm（8像素）': '0.34 mm (8 px)',
    '边距': 'Margen',
    '横向页': 'Página horizontal',
    '逆时针转竖版': 'Girar a vertical (antihorario)',
    '顺时针转竖版': 'Girar a vertical (horario)',
    '合并为 PDF': 'Combinar en PDF',
    '正在检查安装状态…': 'Comprobando instalación…',
    '一键安装': 'Instalar',
    '一键卸载': 'Desinstalar',
    '转换完成 · 文件已暂存': 'Listo · archivos en espera',
    '全部下载': 'Descargar todo',
    '打开输出文件夹': 'Abrir carpeta de salida',
    'Word 渲染由本机引擎完成 · PDF 合并不经引擎、无损按页拼接 · 转换完成后先暂存，点击“下载”才保存到上方目录（默认下载文件夹）· v3.5':
      'La conversión la hace el motor de Word local · la combinación de PDF es sin pérdida, página a página, sin motor · los resultados quedan en espera y se guardan en la carpeta de salida al pulsar “Descargar” (por defecto Descargas) · v3.5',
    '默认：下载文件夹': 'Por defecto: carpeta Descargas',
    '打开文件管理器选择文件夹': 'Abrir el selector de carpeta',
    '恢复默认（下载文件夹）': 'Restablecer (Descargas)',
    '取消勾选则队列中每个文件单独转为 PDF': 'Desmarca para convertir cada archivo por separado',
    '移除队列中全部文件': 'Quitar todos los archivos de la cola',
    '移除': 'Quitar',
    '留空 = 第一个文件名': 'Vacío = nombre del primer archivo',
    '合并后按源文件序号在页面角落打小黑点：奇数文件 1 点；偶数文件按「规则」决定打 3 点或不打点。仅“合并为 PDF”时生效。':
      'Tras combinar, marca un punto en una esquina según el índice de origen: archivos impares 1 punto; pares 3 puntos o ninguno según la «Regla». Solo se aplica a «Combinar en PDF».',
    '打点规则：奇数文件恒为 1 点；偶数文件可打 3 点（防漏印）或者完全不打点': 'Regla: impares siempre 1 punto; pares 3 puntos (para evitar omisiones) o ninguno',
    '区分点所在角落（按竖版纸张）': 'Esquina del punto (página vertical)',
    '点的物理大小（毫米）。600dpi 下 0.085mm≈2×2 像素，0.13mm≈3×3，0.17mm≈4×4，0.25mm≈6×6，0.34mm≈8×8':
      'Tamaño real del punto (mm). A 600 ppp: 0.085mm≈2×2 px, 0.13mm≈3×3, 0.17mm≈4×4, 0.25mm≈6×6, 0.34mm≈8×8',
    '区分点距纸张边缘的距离（毫米）。太靠近纸边可能落入打印机不可打印区，默认 6mm': 'Distancia al borde de la página (mm). Demasiado cerca puede caer en el área no imprimible; por defecto 6 mm',
    '横向页面转成竖版的方向（打印统一按 A4 竖版出纸，点位固定在纸上的同一位置）': 'Dirección de giro de páginas horizontales (impresión en A4 vertical; el punto queda en el mismo sitio)',
    '创建桌面与开始菜单快捷方式，并登记到「控制面板 → 程序和功能」': 'Crea accesos directos en Escritorio e Inicio y registra en Panel de control → Programas',
    '删除快捷方式、系统登记项与配置缓存': 'Elimina accesos directos, registro y caché de configuración',

    '未检测到可用引擎': 'No se detectó ningún motor',
    '引擎检测失败': 'Error al detectar el motor',
    '队列中包含 PDF，输出类型已切换为 PDF': 'La cola contiene un PDF; tipo de salida cambiado a PDF',
    '合并为 DOCX': 'Combinar en DOCX',
    '全部转为 PDF': 'Convertir todo a PDF',
    '全部转出 PDF（拷贝）': 'Exportar todo como PDF (copia)',
    '请先添加文件': 'Añade archivos primero',
    '任务已提交，正在启动引擎…': 'Tarea enviada, iniciando el motor…',
    '任务提交失败': 'Error al enviar la tarea',
    '完成': 'Hecho',
    '处理失败': 'Error de procesamiento',
    '下载': 'Descargar',
    '下载失败': 'Error de descarga',
    '保存中…': 'Guardando…',
    '已下载': 'Descargado',
    '已全部下载': 'Todo descargado',
    '下载完成': 'Descarga completada',
    '全部文件已保存到输出目录': 'Todos los archivos guardados en la carpeta de salida',
    '队列已清空': 'Cola vaciada',
    '输出目录已更新': 'Carpeta de salida actualizada',
    '已恢复默认（下载文件夹）': 'Restablecido (carpeta Descargas)',
    '设置失败': 'Error al guardar la configuración',
    '请在弹出的对话框中选择文件夹…': 'Elige una carpeta en el diálogo…',
    '打开对话框失败，请手动输入路径': 'No se pudo abrir el diálogo; escribe la ruta manualmente',
    '桌面快捷方式': 'Acceso en Escritorio',
    '开始菜单': 'Menú Inicio',
    '系统登记': 'Registro de Windows',
    '未安装': 'No instalado',
    '安装状态未知': 'Estado desconocido',
    '正在安装…': 'Instalando…',
    '安装完成': 'Instalación completa',
    '安装未完全成功，请查看日志': 'Instalación parcial; revisa el registro',
    '安装失败': 'Error de instalación',
    '正在卸载…': 'Desinstalando…',
    '已卸载': 'Desinstalado',
    '卸载未完全成功，请查看日志': 'Desinstalación parcial; revisa el registro',
    '卸载失败': 'Error de desinstalación',

    '上传失败：{x}': 'Error de subida: {x}',
    '任务提交失败：{x}': 'Error al enviar la tarea: {x}',
    '失败：{x}': 'Error: {x}',
    '安装失败：{x}': 'Error de instalación: {x}',
    '卸载失败：{x}': 'Error de desinstalación: {x}',
    '下载失败：{x}': 'Error de descarga: {x}',
    '✓ 已保存：{x}': '✓ Guardado: {x}',
    '已安装 · {x}': 'Instalado · {x}'
  };

  var RU = {
    'Word PDF转换器': 'Конвертер Word PDF',
    '渲染引擎': 'Движок',
    '检测中…': 'Определение…',
    '将 Word / PDF 文件拖放到此处': 'Перетащите сюда файлы Word / PDF',
    '或 点击选择文件 · 支持 .doc / .docx / .docm / .rtf / .txt / .pdf': 'или нажмите, чтобы выбрать файлы · .doc / .docx / .docm / .rtf / .txt / .pdf',
    '队列为空 · 拖入文件后可拖动卡片调整合并顺序': 'Очередь пуста · добавьте файлы и перетаскивайте карточки для порядка',
    '输出目录': 'Папка вывода',
    '浏览…': 'Обзор…',
    '应用': 'Применить',
    '默认': 'По умолчанию',
    '合并为一份': 'Объединить в один файл',
    '清空队列': 'Очистить очередь',
    '名称': 'Имя',
    '类型': 'Тип',
    'DOCX（仅合并）': 'DOCX (только объединение)',
    'PDF（合并后转换）': 'PDF (конвертировать после объединения)',
    '区分点': 'Метки-точки',
    '规则': 'Правило',
    '奇数 1 点 · 偶数不标记': 'Нечётные: 1 точка · чётные: без метки',
    '奇数 1 点 · 偶数 3 点': 'Нечётные: 1 точка · чётные: 3 точки',
    '左下角': 'Снизу слева',
    '右下角': 'Снизу справа',
    '左上角': 'Сверху слева',
    '右上角': 'Сверху справа',
    '大小': 'Размер',
    '0.085mm（2像素）': '0,085 мм (2 px)',
    '0.13mm（3像素）': '0,13 мм (3 px)',
    '0.17mm（4像素）': '0,17 мм (4 px)',
    '0.25mm（6像素）': '0,25 мм (6 px)',
    '0.34mm（8像素）': '0,34 мм (8 px)',
    '边距': 'Отступ',
    '横向页': 'Альбомные стр.',
    '逆时针转竖版': 'Против часовой в книжную',
    '顺时针转竖版': 'По часовой в книжную',
    '合并为 PDF': 'Объединить в PDF',
    '正在检查安装状态…': 'Проверка установки…',
    '一键安装': 'Установить',
    '一键卸载': 'Удалить',
    '转换完成 · 文件已暂存': 'Готово · файлы во временном хранилище',
    '全部下载': 'Скачать всё',
    '打开输出文件夹': 'Открыть папку вывода',
    'Word 渲染由本机引擎完成 · PDF 合并不经引擎、无损按页拼接 · 转换完成后先暂存，点击“下载”才保存到上方目录（默认下载文件夹）· v3.5':
      'Рендер Word выполняет локальный движок · PDF объединяются без движка, без потерь постранично · результат сначала во временном хранилище; «Скачать» сохранит его в папку вывода (по умолчанию «Загрузки») · v3.5',
    '默认：下载文件夹': 'По умолчанию: папка «Загрузки»',
    '打开文件管理器选择文件夹': 'Открыть диалог выбора папки',
    '恢复默认（下载文件夹）': 'Сбросить на «Загрузки»',
    '取消勾选则队列中每个文件单独转为 PDF': 'Снимите флажок, чтобы конвертировать каждый файл отдельно',
    '移除队列中全部文件': 'Убрать все файлы из очереди',
    '移除': 'Убрать',
    '留空 = 第一个文件名': 'Пусто = имя первого файла',
    '合并后按源文件序号在页面角落打小黑点：奇数文件 1 点；偶数文件按「规则」决定打 3 点或不打点。仅“合并为 PDF”时生效。':
      'После объединения ставит точку в углу страницы по номеру исходного файла: нечётные — 1 точка, чётные — 3 точки или без метки по «Правилу». Только для «Объединить в PDF».',
    '打点规则：奇数文件恒为 1 点；偶数文件可打 3 点（防漏印）或者完全不打点': 'Правило: нечётные всегда 1 точка; чётные — 3 точки (защита от пропусков печати) или без метки',
    '区分点所在角落（按竖版纸张）': 'Угол метки (книжная страница)',
    '点的物理大小（毫米）。600dpi 下 0.085mm≈2×2 像素，0.13mm≈3×3，0.17mm≈4×4，0.25mm≈6×6，0.34mm≈8×8':
      'Физический размер точки (мм). При 600 dpi: 0,085 мм ≈ 2×2 px, 0,13 ≈ 3×3, 0,17 ≈ 4×4, 0,25 ≈ 6×6, 0,34 ≈ 8×8',
    '区分点距纸张边缘的距离（毫米）。太靠近纸边可能落入打印机不可打印区，默认 6mm': 'Отступ от края листа (мм). Слишком близко может попасть в непечатаемую зону; по умолчанию 6 мм',
    '横向页面转成竖版的方向（打印统一按 A4 竖版出纸，点位固定在纸上的同一位置）': 'Направление поворота альбомных страниц в книжные (печать A4 книжная, метка на одном месте листа)',
    '创建桌面与开始菜单快捷方式，并登记到「控制面板 → 程序和功能」': 'Создать ярлыки на рабочем столе и в меню «Пуск», зарегистрировать в «Установка и удаление программ»',
    '删除快捷方式、系统登记项与配置缓存': 'Удалить ярлыки, запись в реестре и кэш настроек',

    '未检测到可用引擎': 'Движок не найден',
    '引擎检测失败': 'Ошибка определения движка',
    '队列中包含 PDF，输出类型已切换为 PDF': 'В очереди есть PDF — тип вывода переключён на PDF',
    '合并为 DOCX': 'Объединить в DOCX',
    '全部转为 PDF': 'Конвертировать всё в PDF',
    '全部转出 PDF（拷贝）': 'Экспортировать всё в PDF (копия)',
    '请先添加文件': 'Сначала добавьте файлы',
    '任务已提交，正在启动引擎…': 'Задача отправлена, запуск движка…',
    '任务提交失败': 'Не удалось отправить задачу',
    '完成': 'Готово',
    '处理失败': 'Ошибка обработки',
    '下载': 'Скачать',
    '下载失败': 'Ошибка скачивания',
    '保存中…': 'Сохранение…',
    '已下载': 'Скачано',
    '已全部下载': 'Всё скачано',
    '下载完成': 'Скачивание завершено',
    '全部文件已保存到输出目录': 'Все файлы сохранены в папку вывода',
    '队列已清空': 'Очередь очищена',
    '输出目录已更新': 'Папка вывода обновлена',
    '已恢复默认（下载文件夹）': 'Сброшено на «Загрузки»',
    '设置失败': 'Ошибка сохранения настроек',
    '请在弹出的对话框中选择文件夹…': 'Выберите папку в открывшемся диалоге…',
    '打开对话框失败，请手动输入路径': 'Не удалось открыть диалог; введите путь вручную',
    '桌面快捷方式': 'Ярлык на рабочем столе',
    '开始菜单': 'Меню «Пуск»',
    '系统登记': 'Запись в системе',
    '未安装': 'Не установлено',
    '安装状态未知': 'Статус установки неизвестен',
    '正在安装…': 'Установка…',
    '安装完成': 'Установлено',
    '安装未完全成功，请查看日志': 'Установка частично не удалась — см. журнал',
    '安装失败': 'Ошибка установки',
    '正在卸载…': 'Удаление…',
    '已卸载': 'Удалено',
    '卸载未完全成功，请查看日志': 'Удаление частично не удалось — см. журнал',
    '卸载失败': 'Ошибка удаления',

    '上传失败：{x}': 'Ошибка загрузки: {x}',
    '任务提交失败：{x}': 'Ошибка отправки задачи: {x}',
    '失败：{x}': 'Ошибка: {x}',
    '安装失败：{x}': 'Ошибка установки: {x}',
    '卸载失败：{x}': 'Ошибка удаления: {x}',
    '下载失败：{x}': 'Ошибка скачивания: {x}',
    '✓ 已保存：{x}': '✓ Сохранено: {x}',
    '已安装 · {x}': 'Установлено · {x}'
  };

  var ZH_TW = (window.__WPC_ZH_TW__ || {});
  var ZH_CN = {};

  var DICTS = { 'zh-CN': ZH_CN, 'zh-TW': ZH_TW, en: EN, ja: JA, ko: KO, es: ES, ru: RU };

  Object.assign(EN, { '深色模式': 'Dark', '浅色模式': 'Light' });
  Object.assign(JA, { '深色模式': 'ダーク', '浅色模式': 'ライト' });
  Object.assign(KO, { '深色模式': '다크', '浅色模式': '라이트' });
  Object.assign(ES, { '深色模式': 'Oscuro', '浅色模式': 'Claro' });
  Object.assign(RU, { '深色模式': 'Тёмная', '浅色模式': 'Светлая' });
  Object.assign(ZH_TW, { '深色模式': '深色模式', '浅色模式': '淺色模式' });
  var SUPPORTED = LANGS.map(function (l) { return l.code; });
  var PATTERNS = [
    [/^上传失败：(.+)$/, '上传失败：{x}'],
    [/^任务提交失败：(.+)$/, '任务提交失败：{x}'],
    [/^失败：(.+)$/, '失败：{x}'],
    [/^安装失败：(.+)$/, '安装失败：{x}'],
    [/^卸载失败：(.+)$/, '卸载失败：{x}'],
    [/^下载失败：(.+)$/, '下载失败：{x}'],
    [/^✓ 已保存：(.+)$/, '✓ 已保存：{x}'],
    [/^已安装 · (.+)$/, '已安装 · {x}']
  ];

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

  function lookup(text) {
    if (lang === 'zh-CN') return text;
    var d = DICTS[lang] || {};
    if (d[text] != null) return d[text];
    var nd = normDict(lang);
    var n = strip(text);
    if (nd[n] != null) return nd[n];
    if (EN[text] != null) return EN[text];
    var en = normDict('en');
    if (en[n] != null) return en[n];
    // 「已安装 · 桌面快捷方式 / 开始菜单 / 系统登记」：内部各部件也要逐段翻译
    var instM = n.match(/^已安装·(.+)$/);
    if (instM) {
      var itmpl = (DICTS[lang] && DICTS[lang]['已安装 · {x}']) || EN['已安装 · {x}'] || '已安装 · {x}';
      var inner = instM[1].split('/').map(function (x) { return lookup(x); }).join(' / ');
      return itmpl.replace('{x}', inner);
    }
    for (var i = 0; i < PATTERNS.length; i++) {
      var m = n.match(PATTERNS[i][0]);
      if (m) {
        var key = PATTERNS[i][1];
        var tmpl = (DICTS[lang] && DICTS[lang][key]) || EN[key] || key;
        return tmpl.replace('{x}', m[1]);
      }
    }
    return text;
  }

  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, CODE: 1, PRE: 1, TEXTAREA: 1 };
  var CJK = /[\u3400-\u9fff\uf900-\ufaff]/;
  var ATTRS = ['title', 'placeholder', 'aria-label'];

  function skipped(el) {
    var p = el;
    while (p && p.nodeType === 1) {
      if (p.hasAttribute && p.hasAttribute('data-i18n-skip')) return true;
      if (SKIP_TAGS[p.tagName]) return true;
      p = p.parentNode;
    }
    return false;
  }

  function translateText(node) {
    var parent = node.parentNode;
    if (!parent || parent.nodeType !== 1) return;
    if (skipped(parent)) return;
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
    var out = lookup(core);
    var finalText = m[1] + out + m[3];
    node.__i18nOut = finalText;
    if (node.nodeValue !== finalText) node.nodeValue = finalText;
  }

  function translateAttr(el, name) {
    var val = el.getAttribute(name);
    if (val == null || !CJK.test(val)) return;
    if (!el.__i18nAttrs) el.__i18nAttrs = {};
    var store = el.__i18nAttrs;
    if (store[name + '_out'] !== undefined && val !== store[name + '_out']) {
      store[name] = val;
      delete store[name + '_out'];
    }
    var src = store[name] !== undefined ? store[name] : val;
    store[name] = src;
    var out = lookup(src);
    store[name + '_out'] = out;
    if (val !== out) el.setAttribute(name, out);
  }

  function walk(root) {
    if (!root || root.nodeType !== 1) return;
    if (skipped(root)) return;
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var n;
    while ((n = w.nextNode())) translateText(n);
    var els = [];
    if (root.matches && root.matches('[title],[placeholder],[aria-label]')) els.push(root);
    var list = root.querySelectorAll ? root.querySelectorAll('[title],[placeholder],[aria-label]') : [];
    for (var i = 0; i < list.length; i++) els.push(list[i]);
    els.forEach(function (el) {
      if (skipped(el)) return;
      ATTRS.forEach(function (a) { if (el.hasAttribute(a)) translateAttr(el, a); });
    });
  }

  function applyAll() {
    if (document.body) walk(document.body);
    var sel = document.getElementById('langSelect');
    if (sel) sel.value = lang;
    document.documentElement.setAttribute('lang', lang);
  }

  function setLang(code) {
    if (SUPPORTED.indexOf(code) < 0) return;
    lang = code;
    try { localStorage.setItem(STORAGE_KEY, code); } catch (e) {}
    applyAll();
  }

  function start() {
    applyAll();
    var sel = document.getElementById('langSelect');
    if (sel) {
      sel.innerHTML = '';
      LANGS.forEach(function (l) {
        var o = document.createElement('option');
        o.value = l.code; o.textContent = l.label;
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
    obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  window.WPC_I18N = { t: lookup, setLang: setLang, getLang: function () { return lang; }, start: start };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
