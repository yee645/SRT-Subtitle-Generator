# -*- coding: utf-8 -*-
"""
內建素材現場產生（剪輯器 E-13a2）：照 `subtitle/builtinassets.py` 的清單用 QPainter 畫成 PNG，倒數片的三張畫格
再用 ffmpeg 接成一支 3 秒的 mp4。第一次打開全域素材庫時由 `gui_qt/media_bin.py` 叫用。
"""
import os
import subprocess
import tempfile

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

from subtitle import builtinassets


def _image(size, transparent=False):
    image = QImage(int(size[0]), int(size[1]), QImage.Format_ARGB32)
    image.fill(Qt.transparent if transparent else Qt.black)
    return image


def draw_background(spec):
    """純色底或漸層底（上 → 下）。"""
    draw = spec["draw"]
    image = _image(draw["size"])
    painter = QPainter(image)
    try:
        if draw["type"] == "solid":
            painter.fillRect(image.rect(), QColor(draw["colors"][0]))
        else:
            gradient = QLinearGradient(0, 0, 0, image.height())
            gradient.setColorAt(0.0, QColor(draw["colors"][0]))
            gradient.setColorAt(1.0, QColor(draw["colors"][1]))
            painter.fillRect(image.rect(), QBrush(gradient))
    finally:
        painter.end()
    return image


def draw_shape(spec):
    """透明底的圖形：白色填滿或描邊、外面一圈深色細邊（放在亮的畫面上也看得到）。"""
    draw = spec["draw"]
    width, height = draw["size"]
    image = _image(draw["size"], transparent=True)
    fill, edge = QColor(draw["colors"][0]), QColor(draw["colors"][1])
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    try:
        path = QPainterPath()
        strokes = []
        for part in builtinassets.shape_parts(draw["shape"], width, height):
            if part["op"] == "polygon":
                one = QPainterPath()
                one.addPolygon(QPolygonF([QPointF(x, y) for x, y in part["points"]]))
                one.closeSubpath()
            elif part["op"] == "ellipse":
                one = QPainterPath()
                one.addEllipse(QRectF(*part["box"]))
            else:
                one = QPainterPath()
                one.addRoundedRect(QRectF(*part["box"]), part["radius"], part["radius"])
            if part["fill"]:
                path = path.united(one)
            else:
                strokes.append((one, part["stroke"]))
        if not path.isEmpty():
            painter.setPen(QPen(edge, max(2.0, min(width, height) * 0.012), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(fill)
            painter.drawPath(path)
        for one, line in strokes:  # 空心的：先畫寬一點的深色，再畫白色，像描了邊
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(edge, line + max(4.0, line * 0.35), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(one)
            painter.setPen(QPen(fill, line, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(one)
    finally:
        painter.end()
    return image


def draw_countdown_frame(spec, number):
    """倒數的一張畫格：深色底、中間一個大數字、外面一圈細圓。"""
    draw = spec["draw"]
    image = _image(draw["size"])
    back, fore = QColor(draw["colors"][0]), QColor(draw["colors"][1])
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    try:
        painter.fillRect(image.rect(), back)
        side = min(image.width(), image.height())
        ring = QRectF((image.width() - side * 0.7) / 2, (image.height() - side * 0.7) / 2, side * 0.7, side * 0.7)
        painter.setPen(QPen(fore, side * 0.02))
        painter.drawEllipse(ring)
        font = QFont()
        font.setPixelSize(int(side * 0.42))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(image.rect(), Qt.AlignCenter, str(number))
    finally:
        painter.end()
    return image


def build_countdown(spec, out_path):
    """三張畫格接成倒數片；回傳是否成功。"""
    with tempfile.TemporaryDirectory(prefix="srt-countdown-") as folder:
        for i, number in enumerate(builtinassets.countdown_numbers(spec["draw"]["seconds"]), 1):
            if not draw_countdown_frame(spec, number).save(os.path.join(folder, f"{i}.png")):
                return False
        args = builtinassets.countdown_command(os.path.join(folder, "%d.png"), out_path, spec["draw"]["seconds"])
        try:
            result = subprocess.run(["ffmpeg", *args], capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            return False
    return result.returncode == 0 and os.path.isfile(out_path)


def build(root, specs=None):
    """
    把內建素材畫進素材庫資料夾（已經有的檔不重畫）。回傳 (畫好的 specs, 失敗的 [(名稱, 原因)])。
    """
    specs = builtinassets.catalog() if specs is None else specs
    done, failed = [], []
    for spec in specs:
        path = os.path.join(root, *spec["file"].split("/"))
        if os.path.isfile(path):
            done.append(spec)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        kind = spec["draw"]["type"]
        try:
            if kind == "countdown":
                ok = build_countdown(spec, path)
            elif kind == "shape":
                ok = draw_shape(spec).save(path)
            else:
                ok = draw_background(spec).save(path)
        except (OSError, ValueError) as exc:
            failed.append((spec["name"], str(exc)))
            continue
        if ok:
            done.append(spec)
        else:
            failed.append((spec["name"], "產生失敗"))
    return done, failed
