import io

from PIL import Image, ImageDraw, ImageFont


def text_png(text: str) -> bytes:
    img = Image.new("RGB", (1400, 60 + 60 * text.count("\n") + 60), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 34)
    except OSError:
        font = ImageFont.load_default(size=34)
    for i, line in enumerate(text.split("\n")):
        d.text((40, 30 + i * 60), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
