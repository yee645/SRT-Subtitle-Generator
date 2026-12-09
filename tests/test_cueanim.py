# -*- coding: utf-8 -*-
"""
剪輯器 E-13d1：字幕入場、出場動畫（subtitle/cueanim.py）。介面在 test_qt_cue_anim.py。

1. 設定：不認得的種類當「無」、長度夾在範圍裡；逐字動態字幕開著時不套；一句話的說明。
2. 時間：動畫最多占一句的四成；打字機打字的時間。
3. 預覽 frame：淡入淡出的透明度、浮出／滑入的位移、彈出／縮小、打字機打出幾個字；入場出場都移動時出場只淡出。
4. ASS：每一行 Dialogue 前面的標籤（\\fad、\\move、\\t、\\ko）；位置照標頭（置底、置頂、直式短片的邊界）；
   {…} 重點字標籤與 \\N 不算字；沒動畫原樣。
5. 真的燒（有 ffmpeg 時）：動畫做完那一刻跟沒動畫一模一樣（位置對得上）；淡入一開始幾乎看不到；
   浮出一開始字在下面；打字機打到一半只出現一半的字；burner.burn_filter、burn_subtitles 都有套。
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
check("預設沒有動畫", cueanim.settings({}) == {"in": "none", "out": "none", "seconds": 0.3}
      and not cueanim.is_on(style()))
check("不認得的種類當無、長度夾在範圍", cueanim.settings({"anim_in": "spin", "anim_out": 3, "anim_seconds": 9})
      == {"in": "none", "out": "none", "seconds": 1.0}
      and cueanim.settings({"anim_seconds": "x"})["seconds"] == 0.3
      and cueanim.settings({"anim_seconds": float("nan")})["seconds"] == 0.3
      and cueanim.settings({"anim_seconds": 0.01})["seconds"] == 0.1)
check("clean_style 照樣留著動畫設定", exporter.clean_style({"anim_in": "fade", "anim_seconds": 0.5})["anim_in"] == "fade")
check("逐字動態字幕開著：不套", not cueanim.is_on(style(anim_in="fade", dynamic_mode="karaoke"))
      and "先不套" in cueanim.describe(style(anim_in="fade", dynamic_mode="word")))
check("說明", cueanim.describe(style(anim_in="rise", anim_out="fade", anim_seconds=0.5)) == "入場往上浮出、出場淡出（0.5 秒）"
      and cueanim.describe(style()) == "字幕沒有動畫")
check("每一種都有說明", set(cueanim.IN_TIPS) == set(cueanim.IN_KINDS) and set(cueanim.OUT_TIPS) == set(cueanim.OUT_KINDS)
      and all(cueanim.IN_TIPS.values()) and all(cueanim.OUT_TIPS.values()))

# ----- 2 -----
check("長句：照設定的長度", cueanim.durations(1.0, 4.0, 0.3, "fade", "fade") == (0.3, 0.3))
check("短句：最多占四成", cueanim.durations(0.0, 0.5, 0.3, "fade", "sink") == (0.2, 0.2))
check("沒有的那邊是 0；打字機沒有淡入", cueanim.durations(0, 3, 0.3, "none", "fade") == (0.0, 0.3)
      and cueanim.durations(0, 3, 0.3, "type", "none") == (0.0, 0.0))
check("打字機：字多時每個字 0.06 秒、最多占六成", cueanim.typing_seconds(4, 0, 3, 0.3) == 0.3
      and abs(cueanim.typing_seconds(20, 0, 3, 0.3) - 1.2) < 1e-9 and abs(cueanim.typing_seconds(40, 0, 3, 0.3) - 1.8) < 1e-9)

# ----- 3 -----
f = cueanim.frame(style(anim_in="fade", anim_out="fade"), 1.0, 3.0, 1.15)
check("淡入一半：透明度一半", abs(f["opacity"] - 0.5) < 1e-6 and f["dx"] == f["dy"] == 0 and f["scale"] == 1)
check("中間：原樣", cueanim.frame(style(anim_in="rise", anim_out="sink"), 1.0, 3.0, 2.0)
      == {"opacity": 1.0, "dx": 0.0, "dy": 0.0, "scale": 1.0, "shown": 0})
f = cueanim.frame(style(anim_in="rise"), 1.0, 3.0, 1.0)
check("浮出一開始：在下面 4%、透明", abs(f["dy"] - 0.04) < 1e-9 and f["opacity"] == 0)
f = cueanim.frame(style(anim_in="slide"), 1.0, 3.0, 1.15)
check("滑入一半：在左邊 3%", abs(f["dx"] + 0.03) < 1e-9)
f = cueanim.frame(style(anim_in="pop"), 1.0, 3.0, 1.15)
check("彈出一半：85% 大", abs(f["scale"] - 0.85) < 1e-9)
f = cueanim.frame(style(anim_out="shrink"), 1.0, 3.0, 3.0)
check("縮小到最後：70%、透明", abs(f["scale"] - 0.7) < 1e-9 and f["opacity"] == 0)
f = cueanim.frame(style(anim_out="sink"), 1.0, 3.0, 2.85)
check("下沉一半：往下 2%", abs(f["dy"] - 0.02) < 1e-9 and abs(f["opacity"] - 0.5) < 1e-6)
f = cueanim.frame(style(anim_out="slide"), 1.0, 3.0, 2.85)
check("滑出一半：往右 3%", abs(f["dx"] - 0.03) < 1e-9)
f = cueanim.frame(style(anim_in="rise", anim_out="slide"), 1.0, 3.0, 2.85)
check("入場出場都移動：出場只淡出（跟燒錄一樣）", f["dx"] == 0 and abs(f["opacity"] - 0.5) < 1e-6)
check("打字機（跟 libass 的 \\ko 一樣）：還沒開始 0 個字、一開始第一個字、一半時三個、打完全部",
      [cueanim.frame(style(anim_in="type"), 1.0, 3.0, t, 4)["shown"] for t in (0.9, 1.0, 1.15, 1.3, 2.0)]
      == [0, 1, 3, 4, 4])
check("打字機沒有淡入", cueanim.frame(style(anim_in="type"), 1.0, 3.0, 1.05, 4)["opacity"] == 1.0)
check("逐字動態字幕開著：預覽也不動", cueanim.frame(style(anim_in="fade", dynamic_mode="word"), 1, 3, 1.0)["opacity"] == 1)

# ----- 4 -----
cues = [{"start": 1.0, "end": 3.0, "text": "你好世界"}, {"start": 4.0, "end": 4.5, "text": "第一行\n第二行"}]
plain = exporter.cues_to_ass(cues, style())
check("沒動畫：原樣", cueanim.animate_ass(plain, style()) == plain)
s = style(anim_in="rise", anim_out="fade")
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, s), s))
check("浮出：\\fad 加 \\move 從下面 43 像素到定位（置底：1080 − 邊界 129）",
      d[0].endswith(",{\\fad(300,300)\\move(960,994,960,951,0,300)}你好世界"), d[0])
check("短句照四成算、換行照留", "\\fad(200,200)\\move(960,994,960,951,0,200)}第一行\\N第二行" in d[1], d[1])
s = style(anim_in="slide", anim_out="sink", position_y=0.1)
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, s), s))
check("置頂：錨點在上邊界；入場出場都移動時出場不移", "\\move(845,108,960,108,0,300)" in d[0]
      and d[0].count("\\move") == 1, d[0])
s = style(anim_out="slide")
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, s), s))
check("只有出場移動：最後 0.3 秒往右滑", "\\fad(0,300)\\move(960,951,1075,951,1700,2000)" in d[0], d[0])
s = style(anim_in="pop", anim_out="shrink")
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, s), s))
check("彈出、縮小：\\t 改大小", "\\fscx70\\fscy70\\t(0,300,\\fscx100\\fscy100)\\t(1700,2000,\\fscx70\\fscy70)" in d[0], d[0])
s = style(anim_in="type", emphasis_enabled=True, emphasis_words="世界")
d = dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, s), s))
ks = [int(k) for k in re.findall(r"\\ko(\d+)", d[0])]
check("打字機：每個字一個 \\ko、加起來是打字時間、還沒打的字全透明",
      len(ks) == 4 and sum(ks) == 30 and "\\2a&HFF&" in d[0], d[0])
check("打字機：重點字標籤不算字、原樣留著", "\\1c" in d[0] and cueanim.count_chars(d[0].split(",", 9)[9]) == 4)
ks = re.findall(r"\\ko(\d+)", dialogues(cueanim.animate_ass(exporter.cues_to_ass(cues, s), s))[1])
check("打字機：換行不算字", len(ks) == 6)
vert = exporter.cues_to_ass(cues, style(anim_in="rise"), resolution=(1080, 1920), margin_lr=108)
d = dialogues(cueanim.animate_ass(vert, style(anim_in="rise")))
check("直式短片：照 1080×1920 與改過的左右邊界算", "\\move(540,1767,540,1690,0,300)" in d[0], d[0])
s = style(anim_in="fade", dynamic_mode="karaoke")
words = [dict(cues[0], words=[{"start": 1.0, "end": 2.0, "word": "你好"}, {"start": 2.0, "end": 3.0, "word": "世界"}])]
ass = exporter.cues_to_ass(words, s)
check("逐字動態字幕開著：原樣", cueanim.animate_ass(ass, s) == ass)

# ----- 5 -----
if not shutil.which("ffmpeg"):
    print("SKIP 沒有 ffmpeg：略過真的燒")
else:
    tmp = tempfile.mkdtemp()

    def render(st, t, name):
        ass = cueanim.animate_ass(exporter.cues_to_ass([{"start": 1.0, "end": 3.0, "text": "字幕重點測試"}],
                                                       exporter.clean_style(dict(st, font_size=60))),
                                  exporter.clean_style(dict(st, font_size=60)))
        path = os.path.join(tmp, name + ".ass")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(ass)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:size=480x270:d=4:rate=25",
                              "-vf", f"ass={path}", "-ss", str(t), "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True, cwd=tmp).stdout
        return raw

    def lit(raw):
        return sum(1 for b in raw if b > 128)

    def rows(raw, level=128):
        ys = [i // 480 for i, b in enumerate(raw) if b > level]
        return (min(ys), max(ys)) if ys else None

    base = render({}, 2.0, "base")
    check("沒動畫：看得到字", lit(base) > 200, str(lit(base)))
    for kind in ("rise", "slide", "pop", "fade"):
        done = render({"anim_in": kind}, 2.0, kind)
        check(f"入場{cueanim.IN_KINDS[kind]}做完：跟沒動畫一模一樣", done == base, f"{lit(done)} {lit(base)}")
    done = render({"anim_in": "type"}, 2.0, "type")
    check("入場打字機打完：位置一樣、亮的像素差不到 3%（逐字排版有一兩點出入）",
          rows(done) == rows(base) and abs(lit(done) - lit(base)) <= lit(base) * 0.03, f"{lit(done)} {lit(base)}")
    for kind in ("sink", "slide", "shrink", "fade"):
        mid = render({"anim_out": kind}, 2.0, "o" + kind)
        check(f"出場{cueanim.OUT_KINDS[kind]}還沒開始：跟沒動畫一模一樣", mid == base)
    check("淡入一開始：幾乎看不到", lit(render({"anim_in": "fade"}, 1.02, "f0")) < lit(base) * 0.1)
    up = rows(render({"anim_in": "rise", "anim_seconds": 1.0}, 1.4, "r0"), 30)
    check("浮出到一半：字比定位低（270 高的 2%，約 5 像素）", up is not None and up[0] >= rows(base, 30)[0] + 3,
          f"{up} {rows(base, 30)}")
    half = lit(render({"anim_in": "type", "anim_seconds": 1.0}, 1.4, "t5"))
    check("打字機打到一半：大約一半的字", lit(base) * 0.3 < half < lit(base) * 0.7, f"{half} {lit(base)}")
    first = lit(render({"anim_in": "type", "anim_seconds": 1.0}, 1.0, "t0"))
    check("打字機一開始：只有第一個字（還沒打的字邊框也沒有）", 0 < first < lit(base) * 0.3, f"{first} {lit(base)}")

    # burner 兩條路都有套
    out = os.path.join(tmp, "out.mp4")
    seen = {}
    real = burner.cues_to_ass if hasattr(burner, "cues_to_ass") else None
    with burner.burn_filter([{"start": 1.0, "end": 3.0, "text": "字"}], style(anim_in="fade"), out) as flt:
        path = re.search(r"ass='(.*)'", flt).group(1).replace("\\:", ":").replace("\\\\", "\\")
        with open(path, encoding="utf-8") as fh:
            seen["filter"] = fh.read()
    check("剪後輸出順便燒（burn_filter）：有動畫", "\\fad(300,0)" in seen["filter"])
    src = os.path.join(tmp, "src.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:size=320x180:d=2:rate=25",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", src], check=True)
    captured = []
    original = burner.cueanim.animate_ass

    def spy(ass, st, *rest):
        out_ass = original(ass, st, *rest)
        captured.append(out_ass)
        return out_ass

    burner.cueanim.animate_ass = spy
    try:
        burner.burn_subtitles(src, [{"start": 0.2, "end": 1.5, "text": "字"}], out, style(anim_out="sink"))
    finally:
        burner.cueanim.animate_ass = original
    check("一鍵完成燒錄（burn_subtitles）：有動畫", captured and "\\move(" in captured[0] and os.path.getsize(out) > 0)
    del real
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕入場出場動畫（E-13d1）規則測試全數通過。")
