"""The OCR image pipeline and the segment split, without needing Tesseract."""

from __future__ import annotations

import pytest

from invoice_extractor.ocr import PREPROCESS_MODES, preprocess_image, split_ocr_segments


def test_split_keeps_a_two_block_row_apart():
    segments = split_ocr_segments("اسم البائع: مؤسسة وادي النيل للطباعة رقم الفاتورة: 1001")
    assert segments == ["اسم البائع: مؤسسة وادي النيل للطباعة", "رقم الفاتورة: 1001"]


def test_split_leaves_a_single_block_line_alone():
    assert split_ocr_segments("المجموع الفرعى 7,450.00") == ["المجموع الفرعى 7,450.00"]


def test_split_handles_a_customer_row_with_two_labels():
    segments = split_ocr_segments("اسم العميل: مؤسسة السلام للمقاولات طريقة السداد: شيك بنكى")
    assert segments[0] == "اسم العميل: مؤسسة السلام للمقاولات"
    assert segments[1].startswith("طريقة السداد")


def test_split_of_an_empty_line_is_empty():
    assert split_ocr_segments("   ") == []


def test_unknown_preprocess_mode_is_rejected():
    with pytest.raises(ValueError):
        preprocess_image(None, "sharpen")


def test_none_mode_returns_the_image_untouched():
    from PIL import Image

    image = Image.new("RGB", (10, 10), "white")
    assert preprocess_image(image, "none") is image


@pytest.mark.parametrize("mode", [m for m in PREPROCESS_MODES if m not in ("none", "gray")])
def test_binarising_modes_return_a_black_and_white_page(mode):
    pytest.importorskip("cv2")
    from PIL import Image

    image = Image.new("RGB", (60, 40), "white")
    image.paste((20, 60, 40), (0, 0, 60, 10))  # a dark band, like a header
    out = preprocess_image(image, mode)
    assert out.size == image.size
    colours = {pixel for _, pixel in out.convert("L").getcolors(maxcolors=256)}
    assert colours <= {0, 255}
