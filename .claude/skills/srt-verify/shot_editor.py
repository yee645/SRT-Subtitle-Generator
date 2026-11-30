#!/usr/bin/env python3
"""
剪輯器版面（--editor）截圖：空的、開影片＋字幕後左側四區、匯出視窗。

    FONTCONFIG_FILE=/tmp/srt-fonts.conf QT_QPA_PLATFORM=offscreen \
      /tmp/qtv12/bin/python3 .claude/skills/srt-verify/shot_editor.py dark <輸出前綴> [影片] [字幕]

沒給影片就用 ffmpeg 產生 30 秒的測試片（彩條＋音）與一份 5 句的字幕，放在輸出前綴旁邊。
輸出：<前綴>_empty.png、_media、_subtitles、_smart、_health、_cue、_track、_inout、_cut、_editmenu、_segments、_markers、_markerlist、_cutstrip、_cutstrip_preview、_reorder_preview、_ripple、_ripple_select、_bin_buttons、_source_monitor、_export.png。截完用 Read 看，深淺兩色都要看。
"""
import copy
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import config  # noqa: E402
from gui_qt import editor as ed  # noqa: E402
from gui_qt import timeline as tl  # noqa: E402

SRT = """1\n00:00:01,000 --> 00:00:04,000\n歡迎來到這一集的教學\n\n2\n00:00:04,500 --> 00:00:08,000\n今天要講怎麼把字幕做得又快又好\n
3\n00:00:09,000 --> 00:00:13,000\n先把影片拖進來，自動產生字幕\n\n4\n00:00:14,000 --> 00:00:18,000\n接著在時間軸上調整每一句的時間\n
5\n00:00:19,000 --> 00:00:24,000\n最後選好樣式，一鍵輸出\n"""


def demo_media(folder):
    media, srt = os.path.join(folder, "demo.mp4"), os.path.join(folder, "demo.srt")
    if not os.path.exists(media):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "30", "-pix_fmt", "yuv420p",
                        "-c:v", "libx264", "-c:a", "aac", media], check=True)
    with open(srt, "w", encoding="utf-8") as fp:
        fp.write(SRT)
    return media, srt


def main():
    theme, out = sys.argv[1], sys.argv[2]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    media, srt = (sys.argv[3], sys.argv[4]) if len(sys.argv) > 4 else demo_media(os.path.dirname(os.path.abspath(out)))
    app = QApplication([])
    ed.apply_initial_theme(app, theme)
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = tmp
    config.CONFIG_PATH = os.path.join(tmp, "c.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["theme"] = theme
    win = ed.EditorWindow(cfg)
    win.show()
    wait(300)
    win.grab().save(f"{out}_empty.png")
    p = win.player_panel
    p.open_video(media)
    wait(5000)
    p.load_subtitles(srt)
    wait(1500)
    p.player.setPosition(4000)
    wait(800)
    # E-4：素材庫放幾個素材（影片、圖片、聲音），等縮圖抽好
    folder = os.path.dirname(os.path.abspath(out))
    still = os.path.join(folder, "overlay.png")
    song = os.path.join(folder, "music.m4a")
    if not os.path.exists(still):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180",
                        "-frames:v", "1", still], check=True)
    if not os.path.exists(song):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=330",
                        "-t", "5", "-c:a", "aac", song], check=True)
    win.media_bin.add_files([media, still, song])
    for _ in range(100):
        if all(v.get("seconds") or v.get("thumb") for v in win.media_bin.info.values()):
            break
        wait(100)
    wait(300)
    for key in ("media", "subtitles", "smart", "health"):
        win.show_section(key)
        wait(500)
        win.grab().save(f"{out}_{key}.png")
    # E-3a：屬性面板跟著選取換頁（選一句字幕、選一段疊加）
    win.show_section("subtitles")
    p.timeline.select_cue(1, seek=False)
    wait(400)
    win.grab().save(f"{out}_cue.png")
    p.player.setPosition(9000)
    wait(300)
    if p.add_track("overlays", still):
        p.timeline.select_track_item("overlays", 0, seek=False)
        wait(400)
        win.grab().save(f"{out}_track.png")
    p.timeline.select_track_item("", -1, seek=False)
    p.timeline.select_cue(-1, seek=False)
    # E-10a：人工剪掉一段——標好入出點（範圍）、按 X 剪掉之後、編輯選單
    win.show_section("media")
    p.player.setPosition(14000)
    wait(300)
    win.mark("in")
    p.player.setPosition(17500)
    wait(300)
    win.mark("out")
    wait(300)
    win.grab().save(f"{out}_inout.png")
    win.mark("cut")
    wait(400)
    win.grab().save(f"{out}_cut.png")
    edit_menu = win.menuBar().actions()[1].menu()
    edit_menu.popup(win.mapToGlobal(win.menuBar().geometry().bottomLeft()))
    wait(300)
    edit_menu.grab().save(f"{out}_editmenu.png")
    edit_menu.hide()
    p.undo()  # 後面的截圖照舊（沒有手動剪點）
    wait(200)
    # E-10b：主片切成三段、選中間那段
    p.timeline.select_main_segment(0)
    for at in (8.0, 20.0):
        p.player.setPosition(int(at * 1000))
        wait(200)
        win.split_at_playhead()
    p.timeline.select_main_segment(1)
    wait(300)
    win.grab().save(f"{out}_segments.png")
    for _ in range(2):
        p.undo()
    p.timeline.select_main_segment(-1)
    wait(200)
    # E-10c：審片標記（尺規上的旗子、屬性面板的清單）
    for at, note in ((3.0, "開場太慢，剪掉"), (11.0, ""), (22.5, "這句講錯")):
        p.player.setPosition(int(at * 1000))
        wait(150)
        win.add_marker()
        if note:
            p.set_marker_note(len([m for m in p.markers if m["t"] <= at]) - 1, note)
    win.marker_list.select(0)
    wait(300)
    win.grab().save(f"{out}_markers.png")
    from PySide6.QtWidgets import QScrollArea
    area = win.marker_list.parentWidget()
    while area is not None and not isinstance(area, QScrollArea):
        area = area.parentWidget()
    if area is not None:
        area.ensureWidgetVisible(win.marker_list, 0, 40)
        wait(200)
        win.inspector_panel.grab().save(f"{out}_markerlist.png")
    p._set_markers([])
    wait(100)
    # E-10d：剪後條（預覽下面：剪掉的地方收起來、保留片段接在一起）
    saved_cuts = list(p.manual_cuts)
    p._set_manual_cuts([(4.0, 6.5), (14.0, 15.0), (20.0, 22.0)])
    p.player.setPosition(9000)
    wait(300)
    win.grab().save(f"{out}_cutstrip.png")
    win.preview_panel.grab().save(f"{out}_cutstrip_preview.png")
    # E-10e：片段重排（第 3 段搬到最前面）
    p.move_segment(2, 0)
    wait(300)
    win.preview_panel.grab().save(f"{out}_reorder_preview.png")
    p.reset_order()
    # E-10g：剪後檢視（時間軸換成剪後的座標）
    p._set_manual_cuts([(4.0, 6.5), (14.0, 15.0), (20.0, 22.0)])
    wait(200)
    win.ripple_tool.setChecked(True)
    wait(300)
    win.grab().save(f"{out}_ripple.png")
    # E-10g2：剪後檢視裡選一句字幕（框起來）
    if win.ripple_view.model["cues"]:
        win.ripple_view.select("cues", win.ripple_view.model["cue_index"][0])
        wait(100)
        win.timeline_stack.grab().save(f"{out}_ripple_select.png")
    win.ripple_tool.setChecked(False)
    p._set_manual_cuts(saved_cuts)
    wait(100)
    # E-10f：來源監看（素材庫選影片按〔看素材〕、標入出點）
    from PySide6.QtCore import QItemSelectionModel
    from PySide6.QtCore import Qt as _Qt
    for i in range(win.media_bin.list.count()):
        item = win.media_bin.list.item(i)
        if item.data(_Qt.UserRole) == media:
            win.media_bin.list.clearSelection()
            win.media_bin.list.selectionModel().select(win.media_bin.list.indexFromItem(item),
                                                       QItemSelectionModel.Select)
    wait(200)
    win.left_stack.parentWidget().grab().save(f"{out}_bin_buttons.png")
    if win.media_bin.preview_selected():
        sm = win.source_monitor
        for _ in range(60):
            if sm.slider.maximum() > 0:
                break
            wait(100)
        sm.seek(3.0)
        wait(400)
        sm.set_mark("in")
        sm.seek(7.5)
        wait(400)
        sm.set_mark("out")
        wait(300)
        sm.grab().save(f"{out}_source_monitor.png")
        sm.close()
    p._set_manual_cuts(saved_cuts)
    wait(100)
    # E-6b：檢視選單、專注預覽＋放大 2 倍
    view_menu = win.menuBar().actions()[2].menu()
    view_menu.popup(win.mapToGlobal(win.menuBar().geometry().bottomLeft()))
    wait(300)
    view_menu.grab().save(f"{out}_menu.png")
    view_menu.hide()
    win.set_focus_preview(True)
    win.set_preview_zoom(2.0)
    wait(400)
    win.grab().save(f"{out}_focus.png")
    win.set_preview_zoom(1.0)
    win.set_focus_preview(False)
    wait(200)
    # E-7b：剪輯器版面介紹
    g = win.open_guide()
    wait(300)
    g.grab().save(f"{out}_guide.png")
    g.close()
    d = win.open_export()
    wait(500)
    d.grab().save(f"{out}_export.png")
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    win.close()
    print("截圖完成：", out + "_*.png")


if __name__ == "__main__":
    main()
