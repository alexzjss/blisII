from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from backend.app.worker import NO_TEXT_ERROR, extract_document_pages


def test_image_only_pdf_uses_textract_per_page():
    image_pdf = Path(__file__).resolve().parents[1] / "data/demo-uploads/pdf-sem-texto.pdf"
    content = image_pdf.read_bytes()

    class FakeTextract:
        calls = 0

        def detect_document_text(self, *, Document):
            self.calls += 1
            assert Document["Bytes"].startswith(b"%PDF")
            assert len(PdfReader(BytesIO(Document["Bytes"])).pages) == 1
            return {"Blocks": [
                {"BlockType": "LINE", "Text": "Cláusula 4. Prorrogação automática."},
                {"BlockType": "WORD", "Text": "ignored"},
            ]}

    textract = FakeTextract()
    pages, used_ocr = extract_document_pages(content, textract_client=textract)

    assert used_ocr is True
    assert textract.calls == 1
    assert pages == ["Cláusula 4. Prorrogação automática."]


def test_textract_failure_keeps_existing_no_text_error():
    image_pdf = Path(__file__).resolve().parents[1] / "data/demo-uploads/pdf-sem-texto.pdf"

    class FailedTextract:
        def detect_document_text(self, **kwargs):
            raise RuntimeError("Textract unavailable")

    with pytest.raises(ValueError) as exc:
        extract_document_pages(image_pdf.read_bytes(), textract_client=FailedTextract())
    assert str(exc.value) == NO_TEXT_ERROR


def test_text_pdf_does_not_call_textract():
    pdf = Path(__file__).resolve().parents[1] / "data/demo-uploads/alfa-aditivo-1.pdf"

    class UnexpectedTextract:
        def detect_document_text(self, **kwargs):
            raise AssertionError("Textract should only handle image-only documents")

    pages, used_ocr = extract_document_pages(
        pdf.read_bytes(), textract_client=UnexpectedTextract()
    )

    assert used_ocr is False
    assert pages and sum(map(len, pages)) >= 200


def test_empty_textract_result_keeps_existing_no_text_error():
    image_pdf = Path(__file__).resolve().parents[1] / "data/demo-uploads/pdf-sem-texto.pdf"

    class EmptyTextract:
        def detect_document_text(self, **kwargs):
            return {"Blocks": []}

    with pytest.raises(ValueError) as exc:
        extract_document_pages(image_pdf.read_bytes(), textract_client=EmptyTextract())
    assert str(exc.value) == NO_TEXT_ERROR
