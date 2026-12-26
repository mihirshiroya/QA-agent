from io import BytesIO

from PIL import Image, ImageChops
from playwright.sync_api import Page

THRESHOLD = 0.001


def capture(page: Page) -> bytes:
    page.set_viewport_size({"width": 1024, "height": 768})
    page.add_style_tag(
        content="*{font-family:'DejaVu Sans'!important;transition:none!important}"
    )
    page.evaluate("document.fonts.ready")
    return page.locator("article").first.screenshot(
        animations="disabled",
        caret="hide",
        mask=[page.locator("input:not([type=hidden])")],
    )


def compare(before: bytes, after: bytes) -> tuple[float, bytes]:
    a, b = [Image.open(BytesIO(x)).convert("RGB") for x in (before, after)]
    size = (max(a.width, b.width), max(a.height, b.height))
    diff = ImageChops.difference(a.crop((0, 0, *size)), b.crop((0, 0, *size)))
    r, g, blue = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), blue).point(
        lambda v: 255 if v else 0
    )
    score = 1.0 if a.size != b.size else mask.histogram()[255] / (size[0] * size[1])
    marked = Image.new("RGB", size, "white")
    marked.paste("#cd1350", mask=mask)
    buf = BytesIO()
    marked.save(buf, format="PNG")
    return score, buf.getvalue()
