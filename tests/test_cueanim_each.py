# -*- coding: utf-8 -*-
"""
剪輯器 E-13d2：每一句自己的入場出場動畫（cueanim.effective、animate_ass 的 cues）。介面在 test_qt_cue_anim_each.py。

1. effective：字幕有寫就用字幕的、沒寫跟著整份、"none"＝這句不要、不認得的當沒寫；長度一律照整份。
2. is_on／has_own：整份沒動畫、只有某一句有也算；動態字幕開著一律不算。
3. animate_ass：整份沒動畫時只有那一句動；整份有動畫時寫 none 的那一句不動；行數對不上只用整份的；
   預覽 frame 也照那一句。
4. 真的燒（有 ffmpeg 時）：burn_filter、burn_subtitles 都照每一句的設定。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import burner, cueanim, exporter  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def style(**kw):
    return exporter.clean_style(kw)


def dialogues(ass):
    return [line for line in ass.split("\n") if line.startswith("Dialogue:")]


# ----- 1 -----
whole = style(anim_in="fade", anim_out="sink", anim_seconds=0.5)
check("沒寫：跟著整份", cueanim.effective(whole, {"text": "a"}) == {"in": "fade", "out": "sink", "seconds": 0.5})
check("有寫：用字幕的、長度照整份", cueanim.effective(whole, {"anim_in": "type", "anim_out": "none"})
      == {"in": "type", "out": "none", "seconds": 0.5})
check("不認得的當沒寫", cueanim.effective(whole, {"anim_in": "spin", "anim_out": 3}) == cueanim.settings(whole))
check("沒給 cue：照整份", cueanim.effective(whole) == cueanim.settings(whole))

# ----- 2 -----
check("整份沒動畫、這句有：算有", not cueanim.is_on(style()) and cueanim.is_on(style(), {"anim_in": "pop"}))
check("整份有、這句寫 none：算沒有", not cueanim.is_on(whole, {"anim_in": "none", "anim_out": "none"}))
check("動態字幕開著：一律不算", not cueanim.is_on(style(dynamic_mode="word"), {"anim_in": "pop"}))
check("has_own", cueanim.has_own({"anim_in": "none"}) and cueanim.has_own({"anim_out": "fade"})
      and not cueanim.has_own({"text": "a"}) and not cueanim.has_own({"anim_in": "spin"}) and not cueanim.has_own(None))

# ----- 3 -----
cues = [{"start": 1.0, "end": 3.0, "text": "一"}, {"start": 4.0, "end": 6.0, "text": "二", "anim_in": "rise"},
        {"start": 7.0, "end": 9.0, "text": "三"}]
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, style()), style(), cues))
check("整份沒動畫：只有第二句動", d[0].endswith(",一") and d[2].endswith(",三")
      and "\\move(960,994,960,951,0,300)" in d[1] and d[1].endswith("}二"), str(d))
cues2 = [dict(c) for c in cues]
cues2[2]["anim_in"] = "none"
cues2[2]["anim_out"] = "none"
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues2, whole), whole, cues2))
check("整份淡入下沉：第一句照整份、第二句浮出、第三句不動",
      "\\fad(500,500)\\move(960,951,960,994,1500,2000)" in d[0] and "\\move(960,994,960,951,0,500)" in d[1]
      and d[2].endswith(",三"), str(d))
check("行數對不上：只用整份的", dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, style()), style(), cues[:2]))
      == dialogues(exporter.cues_to_ass(cues, style())))
check("動態字幕開著：原樣", cueanim.animate_ass(exporter.cues_to_ass(cues, style(dynamic_mode="karaoke")),
                                       style(dynamic_mode="karaoke"), cues)
      == exporter.cues_to_ass(cues, style(dynamic_mode="karaoke")))
f = cueanim.frame(style(), 4.0, 6.0, 4.15, 1, cues[1])
check("預覽也照那一句", abs(f["opacity"] - 0.5) < 1e-6 and abs(f["dy"] - 0.02) < 1e-9
      and cueanim.frame(style(), 1.0, 3.0, 1.15, 1, cues[0])["opacity"] == 1.0)

# ----- 4 -----
if not shutil.which("ffmpeg"):
    print("SKIP 沒有 ffmpeg：略過真的燒")
else:
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "out.mp4")
    with burner.burn_filter(cues, style(), out) as flt:
        path = re.search(r"ass='(.*)'", flt).group(1).replace("\\:", ":").replace("\\\\", "\\")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    check("剪後輸出順便燒（burn_filter）：照每一句", dialogues(text)[1].count("\\move(") == 1
          and "\\move" not in dialogues(text)[0])
    src = os.path.join(tmp, "src.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:size=320x180:d=2:rate=25",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", src], check=True)
    captured = []
    original = burner.cueanim.animate_ass

    def spy(ass, st, *rest):
        result = original(ass, st, *rest)
        captured.append(result)
        return result

    burner.cueanim.animate_ass = spy
    try:
        burner.burn_subtitles(src, [{"start": 0.2, "end": 1.5, "text": "字", "anim_out": "slide"}], out, style())
    finally:
        burner.cueanim.animate_ass = original
    check("一鍵完成燒錄（burn_subtitles）：照那一句", captured and "\\move(" in captured[0])
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("每一句自己的動畫（E-13d2）規則測試全數通過。")
