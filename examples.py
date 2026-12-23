"""Reproducible engineering fixtures only. No private drawings."""

from PIL import Image, ImageDraw, ImageFilter


def plan(i=0):
    im = Image.new("L", (768, 576), 245)
    p = ImageDraw.Draw(im)
    x, y = 315 + (i % 5) * 23, 245 + (i // 5) * 16
    p.rectangle((80, 56, 688, 520), outline=30, width=6)
    p.line((x, 56, x, 520), 35, 6)
    p.line((x, y, 688, y), 35, 6)
    if i % 2:
        p.line((80, 334, x, 334), 35, 5)
    if i % 3 == 2:
        p.line((x + 154, y, x + 154, 520), 35, 6)
    if i % 4 == 3:
        p.line((x, 135, x, 164), 245, 10)
    if i % 5 == 1:
        p.text((170, 169), "14.89", fill=50, font_size=24)
    return im


def sample(case):
    im = plan(case["layout"])
    kind = case["change"]
    if kind == "diagonal":
        im = Image.new("L", (768, 576), 245)
        p = ImageDraw.Draw(im)
        p.rectangle((90, 44, 670, 530), outline=30, width=4)
        p.line((320, 44, 320, 220, 404, 304, 495, 213, 495, 44), 20, 4)
        p.line((404, 304, 404, 530), 20, 4)
        return im
    if kind == "table":
        page = Image.new("L", (600, 768), 248)
        page.paste(im.resize((570, 375)), (15, 0))
        p = ImageDraw.Draw(page)
        for y in range(430, 731, 42):
            p.line((100, y, 510, y), 25, 3)
        for x in (100, 188, 410, 510):
            p.line((x, 430, x, 724), 25, 3)
        return page
    if kind == "small":
        return im.resize((180, 135))
    if kind == "frame":
        page = Image.new("L", im.size, 245)
        ImageDraw.Draw(page).rectangle((50, 50, 680, 510), outline=30, width=4)
        return page
    if kind == "rotate":
        return im.rotate(9, Image.Resampling.BICUBIC, fillcolor=245)
    if kind == "defocus":
        return im.filter(ImageFilter.GaussianBlur(14))
    if kind == "blank":
        return Image.new("L", im.size, 210)
    if kind == "crop":
        return im.crop((0, 0, 510, 576))
    if kind == "two":
        both = Image.new("L", im.size, 255)
        for x in (0, 384):
            both.paste(im.resize((368, 300)), (x, 140))
        return both
    if kind == "clean":
        return im
    raise ValueError(kind)


if __name__ == "__main__":
    import sys

    plan(3).save(sys.argv[1])
