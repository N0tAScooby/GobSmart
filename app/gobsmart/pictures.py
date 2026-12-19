"""What a card shows besides its text: pictures, masks over them, videos and links. No Anki here."""

import html
import re
from pathlib import PurePosixPath

from .cards import CLOZE, SOUND

IMAGES = {".png", ".jpg", ".jpeg", ".jpe", ".gif", ".webp", ".avif", ".bmp", ".svg"}
VIDEOS = {".mp4", ".webm", ".ogv", ".mov", ".m4v"}
TAG = re.compile(r"<(img|video|source|iframe|embed|object)\b[^>]*?\s(?:src|data)\s*=\s*"
                 r"(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.I)
SHAPE = "image-occlusion:"


def is_shapes(value: str) -> bool:
    """A field that holds Anki's occlusion shapes: drawn, never read as text."""
    return SHAPE in value


def found(value: str) -> list:
    """The pictures, videos and web links in a field's HTML, in order.

    Nothing from the web is loaded by itself: it becomes a link to tap. Ordinary links are left
    to the text."""
    value = re.sub(r"<!--.*?-->|<(style|script)\b.*?</\1\s*>", " ", value, flags=re.S | re.I)
    blocks = []
    for match in TAG.finditer(value):
        tag = match.group(1).lower()
        target = html.unescape(next(g for g in match.groups()[1:] if g is not None)).strip()
        if re.match(r"(?i)(https?:)?//", target):
            link = {"kind": "link", "url": "https:" + target if target.startswith("//") else target}
            if link not in blocks:
                blocks.append(link)
            continue
        suffix = PurePosixPath(target).suffix.lower()
        if tag == "img" and suffix in IMAGES:
            blocks.append({"kind": "image", "file": target})
        elif tag in ("video", "source") and suffix in VIDEOS:
            blocks.append({"kind": "video", "file": target})
    blocks += [{"kind": "video", "file": name} for name in SOUND.findall(value)
               if PurePosixPath(name).suffix.lower() in VIDEOS]
    return blocks


def shapes(value: str, number: int, answer: bool) -> list:
    """Anki's own image occlusion: the masks to draw for card `number`, on one side.

    Coordinates are fractions of the picture. "ask" is what is asked for, "found" the same once
    answered, "hide" another mask that stays on (notes made to hide all)."""
    drawn = []
    for match in CLOZE.finditer(value):
        body = html.unescape(match.group(2))
        if not body.startswith(SHAPE):
            continue
        parts = [p.replace("\\:", ":") for p in re.split(r"(?<!\\):", body[len(SHAPE):])]
        props = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
        active = int(match.group(1)) == number
        if not active and props.get("oi") != "1" and parts[0] != "text":
            continue
        shape = {"shape": parts[0], "state": ("found" if answer else "ask") if active else "hide"}
        try:
            for key in ("left", "top", "width", "height", "rx", "ry", "scale", "fs"):
                if key in props:
                    shape[key] = float(props[key])
            if "points" in props:
                shape["points"] = [[float(n) for n in point.split(",")] for point in props["points"].split()]
        except ValueError:
            continue
        if "text" in props:
            shape["text"] = props["text"]
        drawn.append(shape)
    return drawn


def scalable(svg: bytes) -> bytes:
    """A mask that states only a pixel size would not shrink with its picture: give it a viewBox."""
    tag = re.search(rb"<svg\b[^>]*>", svg)
    if not tag or b"viewBox" in tag.group(0):
        return svg
    size = [re.search(rb"\s" + key + rb"=[\"']([\d.]+)(?:px)?[\"']", tag.group(0)) for key in (b"width", b"height")]
    if not all(size):
        return svg
    box = b' viewBox="0 0 ' + size[0].group(1) + b" " + size[1].group(1) + b'"'
    return svg[:tag.start() + 4] + box + svg[tag.start() + 4:]


def side(card, names: list, answer: bool) -> list:
    """The blocks one side shows. `names`: the fields its template prints."""
    values = [(name, card.fields.get(name, "")) for name in names]
    # Image Occlusion Enhanced: a picture of the masks lies over the picture itself.
    mask = next((b for n, v in values if n.endswith("Mask") for b in found(v) if b["kind"] == "image"), None)
    blocks = [b for n, v in values if not n.endswith("Mask") and not is_shapes(v) for b in found(v)]
    # The answer template repeats the occluded picture, which is a field of the question.
    source = card.fields if answer else dict(values)
    drawn = [s for v in card.fields.values() if is_shapes(v) for s in shapes(v, card.ord + 1, answer)]
    if mask or drawn:
        picture = next((b for b in found(source.get("Image", "")) if b["kind"] == "image"),
                       next((b for b in blocks if b["kind"] == "image"), None))
        if picture:
            covered = dict(picture, **({"over": mask["file"]} if mask else {"masks": drawn}))
            blocks = [covered] + [b for b in blocks if b != picture]
    return blocks
