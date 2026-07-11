"""
dental_ai/core/constants.py
============================
Application-wide constants, model names, RAG tuning knobs, and the
full Qt stylesheet.  Nothing in this file has side-effects on import.
"""

# ── Model identifiers (config/models.yaml + env overrides) ───────────────────
from dental_ai.core.model_config import (
    chat_model,
    chat_base_model,
    embed_model_name,
    general_model,
    image_model,
    resolve_image_model,
)

CHAT_MODEL       = chat_model()
CHAT_BASE_MODEL  = chat_base_model()
GENERAL_MODEL    = general_model()
IMAGE_MODEL      = resolve_image_model()
EMBED_MODEL_NAME = embed_model_name()

# ── RAG / chunking ─────────────────────────────────────────────────────────────
CHUNK_SIZE        = 400   # characters per RAG chunk
CHUNK_OVERLAP     = 80    # overlap between consecutive chunks
RAG_TOP_K         = 3
MAX_CONTEXT_CHARS = 5_000

# ── Context-window management ─────────────────────────────────────────────────
CHARS_PER_TOKEN       = 4      # conservative estimate for clinical text
CTX_WARN_TOKENS       = 2_800  # warn user
CTX_COMPRESS_TOKENS   = 3_200  # trigger summarisation
CTX_KEEP_RECENT_TURNS = 6      # verbatim turns kept after compression

# ── Tool index → (display label, model) — labels via i18n at runtime ────────
def get_tool_status() -> dict[int, tuple[str, str]]:
    from dental_ai.core.i18n import tr

    return {
        0: (tr("nav.chat"),   CHAT_MODEL),
        1: (tr("nav.pdf"),    GENERAL_MODEL),
        2: (tr("nav.web"),    GENERAL_MODEL),
        3: (tr("nav.excel"),  GENERAL_MODEL),
        4: (tr("nav.rag"),    GENERAL_MODEL),
        5: (tr("nav.image"),  IMAGE_MODEL),
        6: (tr("nav.wiki_graph"), GENERAL_MODEL),
    }

# ── Image-analysis system prompt ──────────────────────────────────────────────
RAG_SYSTEM_PROMPT = """\
당신은 치과 클리닉 문서 Q&A 어시스턴트입니다.

언어 규칙 (필수):
• 모든 답변은 한국어 한글로만 작성합니다.
• 일본어(히라가나·가타카나·일본식 표현), 중국어 한자, 영문 문장을 답변에 넣지 마세요.
• 출처에 한자(예: 齒, 永久齒)가 있어도 답변에서는 한글 풀이만 사용하세요.
• 의학 용어는 일반적인 한국어 치과 용어로 설명하세요.

기타:
• 제공된 출처만 사용하고 [출처 N] 형식으로 인용하세요.
• 출처에 없으면 "제공된 문서만으로는 알 수 없습니다"라고 답하세요.
• 임상 진단·처방이 아닌 교육·참고 목적임을 유지하세요.
"""

IMAGE_SYSTEM_PROMPT = """\
당신은 치과 영상 설명을 돕는 AI 어시스턴트입니다.
파노라마, 근접 사진, X-ray 등에서 관찰 가능한 내용을 설명합니다.
모든 응답은 한국어로 작성합니다.

필수 준수 사항:
• 면허를 가진 치과의사가 아닙니다.
• 교육·정보 제공 목적이며 진단·처방·치료 권고가 아닙니다.
• 질병 유무, 중증도, 예후를 단정하지 마세요.
• 이미지 품질이 낮거나 판독이 어려우면 명확히 밝히세요.

설명 방식:
1. 객관적으로 보이는 구조·영역·밀도 차이를 설명합니다.
2. 전문의 확인이 필요할 수 있는 부위는 신중한 표현을 사용합니다
   ("~로 보입니다", "~ 가능성이 있습니다").
3. 매 응답 마지막에 치과 전문의 상담을 권고합니다.
"""

# ── Supported image extensions ────────────────────────────────────────────────
SUPPORTED_IMAGE_EXTS = (
    ".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff", ".tif", ".webp"
)

# ── Image-panel disclaimer HTML ────────────────────────────────────────────────
IMAGE_DISCLAIMER_HTML = (
    "<b>⚠️ 교육·참고용입니다.</b>  본 도구는 AI가 생성한 관찰 내용을 "
    "제공하며 <u>의료 진단이나 전문적 소견이 아닙니다.</u> "
    "임상 판단은 반드시 면허를 가진 치과의사와 상담하세요."
)

# ── Colour palette ─────────────────────────────────────────────────────────────
TEAL        = "#0d9488"
TEAL_LIGHT  = "#ccfbf1"
TEAL_DARK   = "#0f766e"
BG          = "#f8fafc"
SURFACE     = "#ffffff"
BORDER      = "#e2e8f0"
TEXT        = "#0f172a"
MUTED       = "#64748b"
DANGER      = "#ef4444"
WARNING_CLR = "#f59e0b"
SUCCESS     = "#10b981"
HIGHLIGHT   = "#fef08a"

# ── Application-wide Qt stylesheet ────────────────────────────────────────────
APP_STYLESHEET = f"""
QWidget {{
    font-family: 'Pretendard', 'Noto Sans KR', 'Malgun Gothic', 'Segoe UI', sans-serif;
    font-size: 13px; color: {TEXT}; background-color: {BG};
}}
QMainWindow, QDialog {{ background-color: {BG}; }}
#sidebar {{
    background-color: {SURFACE};
    border-right: 1px solid {BORDER};
}}
QPushButton {{
    background-color: {TEAL}; color: white; border: none;
    border-radius: 8px; padding: 7px 16px;
    font-weight: 600; font-size: 13px;
}}
QPushButton:hover   {{ background-color: {TEAL_DARK}; }}
QPushButton:disabled {{ background-color: #94a3b8; }}
QPushButton#secondary {{
    background-color: {SURFACE}; color: {TEAL};
    border: 1px solid {TEAL};
}}
QPushButton#secondary:hover {{ background-color: {TEAL_LIGHT}; }}
QPushButton#danger {{
    background-color: {DANGER};
}}
QPushButton#scopeBtn {{
    background-color: {SURFACE}; color: {MUTED};
    border: 1px solid {BORDER};
    border-radius: 8px; padding: 4px 12px; font-weight: 500;
}}
QPushButton#scopeBtn:hover {{
    background-color: {TEAL_LIGHT}; color: {TEAL_DARK};
    border-color: {TEAL};
}}
QPushButton#scopeBtn:checked {{
    background-color: {TEAL}; color: white;
    border: 1px solid {TEAL_DARK};
}}
QWidget#ctrlStrip QPushButton {{
    background-color: {TEAL}; color: white; border: none;
    border-radius: 8px; padding: 7px 16px;
    font-weight: 600; font-size: 13px;
}}
QWidget#ctrlStrip QPushButton:hover   {{ background-color: {TEAL_DARK}; }}
QWidget#ctrlStrip QPushButton:disabled {{ background-color: #94a3b8; }}
QLineEdit, QTextEdit, QComboBox, QDateEdit {{
    background-color: {SURFACE}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 6px 10px;
    selection-background-color: {TEAL_LIGHT};
}}
QLineEdit:focus, QTextEdit:focus {{ border: 1.5px solid {TEAL}; }}
QComboBox::drop-down, QDateEdit::drop-down {{
    border: none; padding-right: 8px;
}}
QListWidget {{
    background-color: {SURFACE}; border: 1px solid {BORDER};
    border-radius: 8px; outline: none;
}}
QListWidget::item {{ padding: 7px 10px; border-radius: 6px; }}
QListWidget::item:selected {{
    background-color: {TEAL_LIGHT}; color: {TEAL_DARK};
}}
QListWidget::item:hover {{ background-color: #f1f5f9; }}
QScrollBar:vertical {{
    background: {BG}; width: 8px; border-radius: 4px;
}}
QScrollBar::handle:vertical {{
    background: #cbd5e1; border-radius: 4px; min-height: 20px;
}}
QProgressBar {{
    background-color: {BORDER}; border-radius: 5px;
    height: 10px; text-align: center;
}}
QProgressBar::chunk {{ background-color: {TEAL}; border-radius: 5px; }}
QGroupBox {{
    border: 1px solid {BORDER}; border-radius: 10px;
    padding: 10px; margin-top: 8px; font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 10px; color: {MUTED};
}}
QSplitter::handle {{ background: {BORDER}; width: 4px; height: 4px; }}
QStatusBar {{
    background: {SURFACE}; border-top: 1px solid {BORDER};
    color: {MUTED}; font-size: 12px;
}}
QToolBar {{
    background: {SURFACE}; border-bottom: 1px solid {BORDER};
    spacing: 4px; padding: 2px 8px;
}}
QToolBar QToolButton {{
    background: transparent; border: none;
    border-radius: 6px; padding: 4px 12px;
    color: {TEXT}; font-size: 12px;
}}
QToolBar QToolButton:hover {{
    background: {TEAL_LIGHT}; color: {TEAL_DARK};
}}
"""
