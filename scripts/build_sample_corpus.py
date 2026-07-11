#!/usr/bin/env python3
"""Generate sample Korean dental PDFs and Markdown wiki for RAG corpus testing."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

CORPUS = ROOT / "data" / "rag_corpus"
SOURCES = CORPUS / "sources"
WIKI = CORPUS / "wiki"


def _register_font() -> str:
    candidates = [
        Path("C:/Windows/Fonts/malgun.ttf"),
        Path("C:/Windows/Fonts/NanumGothic.ttf"),
    ]
    for fp in candidates:
        if fp.exists():
            name = "KoreanFont"
            pdfmetrics.registerFont(TTFont(name, str(fp)))
            return name
    return "Helvetica"


def _write_pdf(path: Path, title: str, body: str) -> None:
    font = _register_font()
    styles = getSampleStyleSheet()
    style = ParagraphStyle(
        "KoBody",
        parent=styles["Normal"],
        fontName=font,
        fontSize=11,
        leading=16,
    )
    title_style = ParagraphStyle(
        "KoTitle",
        parent=styles["Heading1"],
        fontName=font,
        fontSize=16,
        leading=20,
    )
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    story = [Paragraph(title, title_style), Spacer(1, 12)]
    for para in body.strip().split("\n\n"):
        story.append(Paragraph(para.replace("\n", "<br/>"), style))
        story.append(Spacer(1, 8))
    doc.build(story)


SAMPLES = [
    (
        "01_치과_응급_상담_가이드.pdf",
        "치과 응급 상담 참고 가이드",
        """
        본 문서는 AI RAG 테스트용 교육 자료입니다. 임상 진단을 대체하지 않습니다.

        즉시 내원 권고 (응급): 38.5도 이상 발열, 안면부 급속 종창, 호흡 또는 삼킴 곤란,
        지속적인 출혈, 심한 외상 후 의식 변화.

        24시간 이내 내원: 지속적인 격통, 외상 후 치아 탈구, 급성 종창 동반 통증,
        보철물 탈락으로 연조직 손상이 있는 경우.

        예약 가능: 경미한 냉각감, 치아 파절이나 금이 있으나 통증이 경미한 경우,
        보철물 흔들림만 있는 경우.

        전화 상담 시 환자에게 응급실 또는 119 연락이 필요한지 먼저 확인하세요.
        """,
    ),
    (
        "02_구강_위생_환자_교육.pdf",
        "구강 위생 환자 교육 요약",
        """
        본 문서는 환자 교육 참고용 샘플입니다.

        올바른 칫솔질: 치아와 잇몸 경계를 45도 각도로 닦고, 하루 두 번 이상 2분 이상 실시합니다.
        치실 사용: 인접면에 치실을 넣어 플라크를 제거합니다. 잇몸선 아래까지 부드럽게 통과시킵니다.

        임플란트 관리: 슈퍼플로스 또는 치간칫솔을 사용하고, 정기 검진 간격을 지킵니다.

        소아: 불소도포와 설탕 섭취 조절이 충치 예방에 도움이 됩니다.

        모든 교육 내용은 개인 구강 상태에 따라 치과의사가 조정해야 합니다.
        """,
    ),
    (
        "03_치과_보험_급여_개요.pdf",
        "치과 건강보험 급여 개요 (교육용 요약)",
        """
        본 문서는 RAG 테스트용 교육 요약이며, 최신 고시를 대체하지 않습니다.
        실제 청구 전 건강보험심사평가원 자료를 확인하세요.

        기본 진료: 진찰료, 파노라마 등 영상 진단은 별도 기준과 횟수 제한이 있습니다.

        보존 치료: 아말감, 광중합형 복합레진, 근관치료 등은 부위·치아 번호·연령에 따라 급여 기준이 다릅니다.

        보철: 금속상 완전틀니, 부분틀니, 크라운 등은 대부분 비급여이거나 본인부담률이 적용됩니다.

        임플란트: 65세 이상 등 일정 요건에서 건강보험 적용이 가능하며, 시술 전 요양기관 종별과
        환자 자격을 확인해야 합니다.

        심사 대비: 동일 부위 중복 시술, 단계별 근관치료 기록, 방사선 판독 소견 등이 중요합니다.
        """,
    ),
]

WIKI_SAMPLES = [
    (
        "응급-상담-위키.md",
        """# 치과 응급 상담 위키

> AI RAG 테스트용 교육 자료입니다. 임상 진단을 대체하지 않습니다.

## 즉시 내원

다음 증상이 있으면 **즉시 내원** 또는 응급실·119 연락을 권고합니다.

- 38.5°C 이상의 발열
- 안면부 급속 종창
- 호흡 또는 삼킴 곤란
- 지속적인 출혈
- 심한 외상 후 의식 변화

## 24시간 이내 내원

- 지속적인 격통
- 외상 후 치아 탈구
- 급성 종창 동반 통증
- 보철물 탈락으로 연조직 손상

## 예약 가능

- 경미한 냉·온 자극감
- 치아 파절·금이 있으나 통증이 경미한 경우
- 보철물 흔들림만 있는 경우

## 전화 상담 체크리스트

환자에게 응급실 또는 119 연락이 필요한지 먼저 확인하세요. 통증 강도, 발열 여부, 종창 범위를 기록합니다.
""",
    ),
    (
        "구강위생-환자교육.md",
        """# 구강 위생 환자 교육 위키

환자 교육 참고용 샘플 문서입니다.

## 올바른 칫솔질

치아와 잇몸 경계를 45도 각도로 닦고, 하루 두 번 이상 2분 이상 실시합니다.

## 치실·치간칫솔

인접면에 치실을 넣어 플라크를 제거합니다. 잇몸선 아래까지 부드럽게 통과시킵니다.

## 임플란트 관리

슈퍼플로스 또는 치간칫솔을 사용하고, 정기 검진 간격을 지킵니다.

## 소아 구강 관리

불소도포와 설탕 섭취 조절이 충치 예방에 도움이 됩니다.
""",
    ),
    (
        "급여-참고-위키.md",
        """# 치과 건강보험 급여 참고 위키

> RAG 테스트용 교육 요약이며, 최신 고시를 대체하지 않습니다.

## 기본 진료

진찰료, 파노라마 등 영상 진단은 별도 기준과 횟수 제한이 있습니다.

## 보존 치료

아말감, 광중합형 복합레진, 근관치료 등은 부위·치아 번호·연령에 따라 급여 기준이 다릅니다.

## 보철

금속상 완전틀니, 부분틀니, 크라운 등은 대부분 비급여이거나 본인부담률이 적용됩니다.

## 임플란트

65세 이상 등 일정 요건에서 건강보험 적용이 가능합니다.

## 심사 대비

동일 부위 중복 시술, 단계별 근관치료 기록, 방사선 판독 소견 등이 중요합니다.
""",
    ),
]


def build_pdfs() -> None:
    SOURCES.mkdir(parents=True, exist_ok=True)
    for fname, title, body in SAMPLES:
        path = SOURCES / fname
        _write_pdf(path, title, body)
        print(f"Wrote {path}")


def build_wiki() -> None:
    WIKI.mkdir(parents=True, exist_ok=True)
    for fname, content in WIKI_SAMPLES:
        path = WIKI / fname
        path.write_text(content.strip() + "\n", encoding="utf-8")
        print(f"Wrote {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build sample RAG corpus PDFs and wiki Markdown.")
    parser.add_argument(
        "--wiki",
        action="store_true",
        help="Generate wiki/*.md samples only",
    )
    parser.add_argument(
        "--pdf",
        action="store_true",
        help="Generate PDF samples only",
    )
    parser.add_argument(
        "--ingest-wiki",
        action="store_true",
        help="Run LLM wiki ingest on sample PDFs (requires Ollama)",
    )
    args = parser.parse_args()

    if args.wiki and not args.pdf and not args.ingest_wiki:
        build_wiki()
    elif args.pdf and not args.wiki and not args.ingest_wiki:
        build_pdfs()
    else:
        build_pdfs()
        build_wiki()

    if args.ingest_wiki:
        from dental_ai.core.wiki_ingest import ingest_all_sources
        from dental_ai.core.wiki_graph import rebuild_wiki_graph
        from dental_ai.core.rag_store import all_indexable_files, build_rag_data, save_index
        from dental_ai.workers.threads import get_embed_model

        print("Running wiki ingest (Ollama)...")
        written = ingest_all_sources(force=True)
        print(f"Wiki ingest wrote {len(written)} file(s)")
        rebuild_wiki_graph()
        paths = all_indexable_files()
        if paths:
            model = get_embed_model()
            data = build_rag_data(
                paths,
                lambda t: model.encode(t, show_progress_bar=False),
                incremental=False,
            )
            if data.get("chunks"):
                save_index(data, paths)
                print(f"RAG index: {len(data['chunks'])} chunks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
