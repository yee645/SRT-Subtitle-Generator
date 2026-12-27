# -*- coding: utf-8 -*-
"""
剪輯器 E-16a：〔一鍵完成輸出〕照時間軸還是照原片（subtitle/finishplan.py）。介面在 test_qt_finish_timeline.py。

1. edit_reasons：剪點、重排、素材軌、轉場、畫面調整、輸出規格各寫一句；都沒有是空的。
2. plan：沒有剪輯＝照原片（跟 pipeline.export_and_burn 一樣的檔名）；有剪輯＝一定出剪好的影片（勾燒錄叫 _subtitled，
   沒勾叫 _剪好），字幕檔跟著影片的檔名、.srt 不另外列（剪輯器的輸出順便寫）；輸出資料夾照設定；同名加編號。
3. describe：寫照什麼輸出、為什麼、會出哪些檔；什麼都沒勾的照原片講要勾什麼。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import finishplan  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


media = os.path.join(os.sep, "v", "講座.mp4")
folder = os.path.join(os.sep, "v")

# ----- 1 -----
check("都沒有：空的", finishplan.edit_reasons({}) == [] and finishplan.edit_reasons(
    {"cut_count": 0, "reordered": False, "tracks": 0, "transitions": False, "picture": False, "spec": False}) == [])
check("每一種各一句", finishplan.edit_reasons({"cut_count": 3, "reordered": True, "tracks": 2, "transitions": True,
                                               "picture": True, "spec": True})
      == ["剪掉 3 處", "片段重排過", "素材軌 2 段", "接縫轉場", "主片畫面或聲音調整", "輸出規格"])

# ----- 2 -----
auto = {"export_srt": True, "export_vtt": True, "burn_video": True}
orig = finishplan.plan(media, auto, [], exists=lambda p: False)
check("沒有剪輯：照原片", orig["mode"] == finishplan.ORIGINAL and orig["video"] == os.path.join(folder, "講座_subtitled.mp4")
      and orig["subtitles"] == [(".srt", os.path.join(folder, "講座.srt")), (".vtt", os.path.join(folder, "講座.vtt"))],
      str(orig))
check("照原片沒勾燒錄：沒有影片", finishplan.plan(media, {"export_srt": True}, [], exists=lambda p: False)["video"] is None)
edited = finishplan.plan(media, auto, ["剪掉 3 處"], exists=lambda p: False)
check("有剪輯：照時間軸、剪好的影片燒字幕", edited["mode"] == finishplan.TIMELINE and edited["burn"]
      and edited["video"] == os.path.join(folder, "講座_subtitled.mp4"), str(edited))
check("字幕檔跟著影片的檔名、.srt 不另外列", edited["subtitles"] == [(".vtt", os.path.join(folder, "講座_subtitled.vtt"))])
plain = finishplan.plan(media, {"export_srt": True}, ["素材軌 1 段"], exists=lambda p: False)
check("有剪輯沒勾燒錄：照樣出剪好的影片（_剪好）", plain["video"] == os.path.join(folder, "講座_剪好.mp4")
      and not plain["burn"] and plain["subtitles"] == [])
check("什麼都沒勾也出剪好的影片", finishplan.plan(media, {}, ["剪掉 1 處"], exists=lambda p: False)["video"]
      == os.path.join(folder, "講座_剪好.mp4"))
other = os.path.join(os.sep, "out")
check("輸出資料夾照設定", finishplan.plan(media, dict(auto, output_dir=other), ["剪掉 1 處"],
                                    exists=lambda p: False)["video"] == os.path.join(other, "講座_subtitled.mp4"))
taken = {os.path.join(folder, "講座_subtitled.mp4"), os.path.join(folder, "講座_subtitled (1).mp4"),
         os.path.join(folder, "講座_subtitled (2).vtt")}
again = finishplan.plan(media, auto, ["剪掉 1 處"], exists=taken.__contains__)
check("同名加編號", again["video"] == os.path.join(folder, "講座_subtitled (2).mp4")
      and again["subtitles"] == [(".vtt", os.path.join(folder, "講座_subtitled (2) (1).vtt"))], str(again))
check("照原片也加編號", finishplan.plan(media, auto, [], exists=taken.__contains__)["video"]
      == os.path.join(folder, "講座_subtitled (2).mp4"))

# ----- 3 -----
text = finishplan.describe(edited, ["剪掉 3 處", "素材軌 2 段"])
check("有剪輯：寫照時間軸、為什麼、哪些檔", text == "時間軸上有剪輯（剪掉 3 處、素材軌 2 段），照時間軸輸出："
      "剪好的影片（字幕燒進畫面）＋字幕檔 SRT、VTT（照剪後的時間）。原片不動。", text)
check("沒勾燒錄：寫剪好的影片，明講字幕不燒進畫面（E-33d 收緊）",
      "照時間軸輸出：剪好的影片（字幕不燒進畫面）＋字幕檔 SRT" in finishplan.describe(plain, ["素材軌 1 段"]))
check("照原片：寫照原片與哪些檔", finishplan.describe(orig, []) == "時間軸上沒有剪輯，照原片：匯出 SRT、VTT＋燒錄硬字幕影片。")
check("什麼都沒勾：講要勾什麼", "尚未勾選" in finishplan.describe(finishplan.plan(media, {}, [], exists=lambda p: False), []))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("一鍵完成輸出照時間軸（E-16a）規則測試全數通過。")
