# -*- coding: utf-8 -*-
"""
剪輯器 E-22a：進階匯出設定視窗（`gui_qt/export_settings.py`）與匯出視窗的〔進階設定…〕。
1. 位置：〔進階設定…〕在匯出視窗「剪好的影片」那一段、有提示、FEATURE_MAP 有。
2. 視窗：預設填好；換 WebM → 視訊只剩 VP9／AV1、音訊只剩 Opus、採樣率只剩預設與 48 kHz；只有聲音 → 整塊視訊藏起來；
   PCM → 位元率藏起來、位元深度露出來；ProRes → 位元率編碼、品質、編碼速度藏起來；VBR → 目標與最高位元率；
   自訂寬高 → 寬高那一列；摘要與預估大小跟著變；〔恢復預設〕回到預設。
3. 套用：〔套用〕才換（〔取消〕不變）；寫進設定 qt_output_spec、下面一行摘要跟著變；只有聲音時四個選單裡
   尺寸、幀率、品質停用；匯出用途變「自訂」，選回一個用途時進階欄位一起回到預設。
4. 副檔名：輸出多軌建議的檔名、〔完成輸出〕照時間軸時的檔名照檔案類型；存檔視窗選了別的副檔名也改回來。
5. 真的輸出：只有聲音（WAV 96 kHz 單聲道）照剪點輸出，ffprobe 看沒有畫面、採樣率與聲道對。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None

if PySide6 is None or not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 PySide6 或 ffmpeg")
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
    from PySide6.QtWidgets import QApplication  # noqa: E402

    import config  # noqa: E402
    from gui_qt import editor as ed  # noqa: E402
    from gui_qt import export_settings as es  # noqa: E402
    from gui_qt import player as player_mod  # noqa: E402
    from gui_qt import timeline as tl  # noqa: E402
    from subtitle import exportpurpose, outputspec  # noqa: E402

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp()
    tl.CACHE_ROOT = os.path.join(tmp, "cache")
    config.CONFIG_PATH = os.path.join(tmp, "config.json")

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout_ms=60000):
        waited = 0
        while not cond() and waited < timeout_ms:
            wait(50)
            waited += 50
        return cond()

    def keys(box):
        return [box.itemData(i) for i in range(box.count())]

    def pick(dialog, field, key):
        box = dialog.combos[field]
        box.setCurrentIndex(box.findData(key))

    def row_shown(form, row):
        return form.isRowVisible(row)

    def video_row(name):
        return [f for f, _l in es.VIDEO_ROWS].index(name)

    def audio_row(name):
        return [f for f, _l in es.AUDIO_ROWS].index(name)

    main = os.path.join(tmp, "訪談.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=4",
                    "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", main], check=True)

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    win = ed.EditorWindow(cfg)
    win.resize(1440, 900)
    win.show()
    wait(100)
    p = win.player_panel
    p._ask_discard = lambda *a: "discard"
    p._ask_project_discard = lambda *a: "discard"
    errors = []
    p._show_export_error = errors.append
    p._show_track_error = errors.append

    # ----- 1 -----
    section = win.export_sections["video"]
    check("〔進階設定…〕在「剪好的影片」那一段", section.isAncestorOf(p.spec_more_btn))
    check("〔進階設定…〕有提示", "採樣率" in p.spec_more_btn.toolTip())
    check("FEATURE_MAP 有進階匯出設定", any(path == "player_panel.spec_more_btn" and where == "export"
                                     for _n, path, where in ed.FEATURE_MAP))

    # ----- 2 -----
    d = es.ExportSettingsDialog(outputspec.DEFAULT, 60.0, win)
    d.show()
    wait(50)
    check("預設：填好、spec 就是預設", d.spec() == outputspec.DEFAULT, str(d.spec()))
    check("預設：視訊、音訊都看得到", d.video_box.isVisible() and d.audio_box.isVisible())
    check("預設：固定品質露出品質、藏起位元率", row_shown(d.video_form, video_row("quality"))
          and not row_shown(d.video_form, video_row("vbitrate")))
    check("預設：自訂寬高藏起來", not row_shown(d.video_form, video_row("size")))
    check("預設：每一欄都有提示", all(b.toolTip() for b in d.combos.values()) and all(b.toolTip() for b in d.numbers.values()))
    check("預設：預估大小講無法事先估計", es.ESTIMATE_UNKNOWN in d.estimate_label.text())
    pick(d, "container", "webm")
    check("WebM：視訊只剩 VP9／AV1", keys(d.combos["vcodec"]) == ["vp9", "av1"], str(keys(d.combos["vcodec"])))
    check("WebM：音訊只剩 Opus、採樣率只剩預設與 48 kHz", keys(d.combos["acodec"]) == ["opus"]
          and keys(d.combos["samplerate"]) == ["source", "48000"], str(keys(d.combos["samplerate"])))
    check("WebM：摘要寫副檔名", ".webm" in d.summary_label.text() and "VP9" in d.summary_label.text())
    check("VP9：露出色彩位元深度、藏起設定檔", row_shown(d.video_form, video_row("bitdepth"))
          and not row_shown(d.video_form, video_row("profile")))
    pick(d, "container", "wav")
    check("WAV：整塊視訊藏起來", not d.video_box.isVisible())
    check("WAV：位元率藏起來、位元深度露出來", not row_shown(d.audio_form, audio_row("audio"))
          and row_shown(d.audio_form, audio_row("abits")))
    check("WAV：預估大小（60 秒 48 kHz 立體聲 16 位元）", "11.0 MB" in d.estimate_label.text(), d.estimate_label.text())
    check("WAV：spec 不留視訊欄位", "vcodec" not in d.spec() and d.spec()["container"] == "wav", str(d.spec()))
    pick(d, "container", "mov")
    pick(d, "vcodec", "prores")
    check("ProRes：位元率編碼、品質、編碼速度藏起來，ProRes 種類露出來",
          not any(row_shown(d.video_form, video_row(f)) for f in ("rate", "quality", "speed", "vbitrate"))
          and row_shown(d.video_form, video_row("prores")))
    check("MOV：音訊收 PCM", "pcm" in keys(d.combos["acodec"]))
    pick(d, "container", "mp4")
    check("換回 MP4：ProRes 換成 H.264", d.combos["vcodec"].currentData() == "h264")
    pick(d, "rate", "vbr")
    check("VBR：目標與最高位元率露出來、品質藏起來", row_shown(d.video_form, video_row("vbitrate"))
          and row_shown(d.video_form, video_row("vmaxrate")) and not row_shown(d.video_form, video_row("quality")))
    d.numbers["vbitrate"].setValue(8)
    check("VBR：預估大小", "MB" in d.estimate_label.text() and es.ESTIMATE_UNKNOWN not in d.estimate_label.text())
    check("VBR：最高位元率跟著不小於目標", d.numbers["vmaxrate"].value() >= 8)
    pick(d, "resolution", "custom")
    check("自訂寬高：那一列露出來", row_shown(d.video_form, video_row("size")))
    d.numbers["width"].setValue(1080)
    d.numbers["height"].setValue(1350)
    check("自訂寬高：寫進 spec 與摘要", d.spec().get("width", 1920) == 1080 and "1080×1350" in d.summary_label.text(),
          d.summary_label.text())
    d.reset_btn.click()
    check("〔恢復預設〕：回到預設", d.spec() == outputspec.DEFAULT, str(d.spec()))
    nomedia = es.ExportSettingsDialog({"rate": "vbr"}, 0, win)
    check("沒開影片：預估講還沒開影片", es.ESTIMATE_NO_MEDIA in nomedia.estimate_label.text())
    d.close()
    nomedia.close()

    # ----- 3 -----
    chosen = {"container": "wav", "samplerate": "96000", "channels": "1"}
    real_exec = es.ExportSettingsDialog.exec
    es.ExportSettingsDialog.exec = lambda self: 0
    try:
        check("〔取消〕：回傳 False、規格不變", not p.open_export_settings() and p.output_spec() == outputspec.DEFAULT)
        es.ExportSettingsDialog.exec = lambda self: (self.set_spec(chosen), 1)[1]
        check("〔套用〕：回傳 True", p.open_export_settings())
    finally:
        es.ExportSettingsDialog.exec = real_exec
    spec = p.output_spec()
    check("套用：規格換了", spec.get("container") == "wav" and spec.get("samplerate") == "96000"
          and spec.get("channels") == "1", str(spec))
    check("套用：寫進設定", cfg.get("qt_output_spec") == spec, str(cfg.get("qt_output_spec")))
    check("套用：摘要跟著變", p.spec_label.text().startswith("只有聲音：WAV"), p.spec_label.text())
    check("只有聲音：尺寸、幀率、品質停用", not any(p.spec_boxes[f].isEnabled() for f in ("resolution", "fps", "quality")))
    check("WAV：聲音位元率停用（無損）", not p.spec_boxes["audio"].isEnabled())
    purpose = win.export_purpose
    check("匯出用途變自訂", purpose.current() == exportpurpose.CUSTOM)
    purpose.combo.setCurrentIndex(purpose.combo.findData("youtube"))
    check("選回用途：進階欄位回到預設、對得上用途", set(p.output_spec()) == set(outputspec.FIELDS)
          and purpose.current() == "youtube", str(p.output_spec()))
    check("選回用途：四個選單都能用", all(b.isEnabled() for b in p.spec_boxes.values()))
    p.set_output_spec({"container": "mkv", "vcodec": "h265", "rate": "cbr"})
    check("H.265 CBR：品質停用（看位元率）", not p.spec_boxes["quality"].isEnabled() and p.spec_boxes["fps"].isEnabled())
    check("壞掉的設定讀進來也照常", player_mod.outputspec.normalize({"container": "zip"}) == outputspec.DEFAULT)

    # ----- 4 -----
    p.open_video(main)
    wait_until(lambda: p.timeline.duration > 3.5)
    wait(100)
    asked = []
    p._ask_assemble_path = lambda suggested: asked.append(suggested) or ""
    p.set_main_adjust({"brightness": 0.05})
    p.export_tracks()
    check("輸出多軌：建議檔名照檔案類型", asked and asked[0].endswith("_多軌.mkv"), str(asked))
    plan = win.output_panel.timeline_plan()
    check("〔完成輸出〕照時間軸：檔名照檔案類型", plan and plan[0]["video"].endswith(".mkv"), str(plan))
    from PySide6.QtWidgets import QFileDialog
    real_save = QFileDialog.getSaveFileName
    seen = []
    QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **kw: (seen.append(a) or os.path.join(tmp, "我打錯的.mp4"), ""))
    try:
        got = player_mod.PlayerPanel._ask_assemble_path(p, os.path.join(tmp, "a.mkv"))
        got_cut = p._ask_export_path(os.path.join(tmp, "b.mkv"))
    finally:
        QFileDialog.getSaveFileName = real_save
    check("存檔視窗：選了別的副檔名改回檔案類型的", got.endswith("我打錯的.mkv") and got_cut.endswith("我打錯的.mkv"),
          f"{got} {got_cut}")
    check("存檔視窗：篩選照檔案類型", seen and "*.mkv" in seen[0][3], str(seen[:1]))

    # ----- 5 -----
    p.set_main_adjust({})
    p.set_output_spec(chosen)
    p.mark_in, p.mark_out = 1.0, 2.0
    p._refresh_in_out()
    p.cut_marked_range()
    out = os.path.join(tmp, "只有聲音.wav")
    check("只有聲音：開始輸出", p.export_cuts(out), str(errors))
    wait_until(lambda: not p.exporter.busy, 120000)
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                      "stream=codec_type,codec_name,sample_rate,channels:format=format_name,duration",
                                      "-of", "json", out], capture_output=True, text=True).stdout or "{}")
    streams = info.get("streams", [])
    check("只有聲音：WAV、沒有畫面、96 kHz 單聲道", info.get("format", {}).get("format_name") == "wav"
          and [s["codec_type"] for s in streams] == ["audio"] and streams[0]["sample_rate"] == "96000"
          and streams[0]["channels"] == 1, json.dumps(info)[:300] + str(errors))
    check("只有聲音：剪的長度照舊（剪掉 1 秒）", abs(float(info.get("format", {}).get("duration", 0)) - 3.0) < 0.15)

    win.close()
    wait(50)
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("FAIL:", len(failures)) if failures else print("進階匯出設定視窗（E-22a）測試全數通過。")
sys.exit(1 if failures else 0)
