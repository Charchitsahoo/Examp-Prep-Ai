import pymupdf
import pytest

from app.ingestion.classifier import classify, detect_exam_year
from app.ingestion.layout import Block, reading_order
from app.ingestion.parser import parse_pdf
from app.models import DocType

from .conftest import pdf_bytes


def scanned_pdf(text: str) -> bytes:
    """A page that holds only a picture of the text, like a scan."""
    with pymupdf.open() as source:
        source.new_page().insert_text((72, 100), text, fontsize=18)
        picture = source[0].get_pixmap(dpi=150)
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_image(page.rect, pixmap=picture)
        return doc.tobytes()


def test_pages_keep_their_numbers():
    with pymupdf.open() as doc:
        for word in ("alpha", "beta", "gamma"):
            doc.new_page().insert_text((72, 72), f"This is the {word} page of the document.")
        parsed = parse_pdf(doc.tobytes(), max_ocr_pages=5)
    assert [(p.number, p.ocr_used) for p in parsed.pages] == [(1, False), (2, False), (3, False)]
    assert "beta" in parsed.pages[1].text


def test_two_columns_are_read_one_after_the_other():
    blocks = [
        Block(0, 0, 600, 20, "Title"),
        Block(20, 50, 280, 70, "left 1"),
        Block(320, 50, 580, 70, "right 1"),
        Block(20, 100, 280, 120, "left 2"),
        Block(320, 100, 580, 120, "right 2"),
    ]
    assert reading_order(blocks, 600).split("\n") == [
        "Title", "left 1", "left 2", "right 1", "right 2"
    ]  # fmt: skip


def test_marks_column_stays_beside_its_question():
    blocks = [
        Block(20, 50, 280, 70, "Q1. Explain stacks."),
        Block(540, 50, 580, 70, "(5)"),
        Block(20, 100, 280, 120, "Q2. Explain queues."),
        Block(540, 100, 580, 120, "(10)"),
    ]
    assert reading_order(blocks, 600).split("\n") == [
        "Q1. Explain stacks.", "(5)", "Q2. Explain queues.", "(10)"
    ]  # fmt: skip


def test_scanned_page_is_ocred():
    parsed = parse_pdf(scanned_pdf("Explain binary search trees in detail"), max_ocr_pages=5)
    page = parsed.pages[0]
    assert page.ocr_used
    assert "binary search trees" in " ".join(page.text.lower().split())


def test_ocr_limit_is_reported():
    parsed = parse_pdf(scanned_pdf("Explain heaps"), max_ocr_pages=0)
    assert parsed.pages[0].text == ""
    assert "OCR limit" in parsed.warnings[0]


def test_blank_page_is_not_ocred():
    with pymupdf.open() as doc:
        doc.new_page()
        parsed = parse_pdf(doc.tobytes(), max_ocr_pages=5)
    assert (parsed.pages[0].text, parsed.pages[0].ocr_used) == ("", False)
    assert parse_pdf(pdf_bytes("short"), 5).pages[0].ocr_used is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "B.Tech End Semester Examination, December 2023\nTime: 3 Hours  Max. Marks: 70\n"
            "Answer any five questions.\nQ1. Explain AVL trees. (10)",
            DocType.question_paper,
        ),
        (
            "Syllabus\nCourse Code: CS201\nCourse Objectives\nUnit 1: Arrays\nUnit 2: Trees\n"
            "Text Books\n",
            DocType.syllabus,
        ),
        (
            "Lecture Notes: Chapter 3\nIn this chapter we study heaps. For example, see Figure 1.",
            DocType.study_material,
        ),
        ("Minutes of the club meeting.", DocType.unclassified),
    ],
)
def test_classification(text, expected):
    assert classify(text) == expected


def test_exam_year():
    assert detect_exam_year("End Semester Examination, December 2023") == 2023
    assert detect_exam_year("Summer Examination 2022") == 2022
    # A year with no exam context (e.g. a regulation year) is not trusted.
    assert detect_exam_year("Regulation 2019 scheme") is None
