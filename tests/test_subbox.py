# -*- coding: utf-8 -*-
"""
剪輯器 E-13b2：字幕底條（subtitle/subbox.py）。介面在 test_qt_sub_box.py。

1. 設定：預設沒開；只認 True；顏色看不懂換回預設、不透明度與留邊夾在範圍裡；沒開就不寫欄位；說明。
2. ASS：Default 樣式改成 BorderStyle 3、OutlineColour＝底色＋透明度、Outline＝留邊、Shadow 0；其他欄位不動；沒開原樣。
3. 真的燒（有 ffmpeg 時）：字的四周是底色（半透明時是混出來的顏色）、離字遠的地方還是原畫面；兩行字各自一塊；
   跟入場動畫一起用也行；burner 兩條路都有套。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import burner, cueanim, exporter, subbox  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
check("預設沒開", subbox.settings({}) == {"enabled": False, "color": "#000000", "opacity": 60, "padding": 10})
check("只認 True", not subbox.settings({"box_enabled": "true"})["enabled"]
      and not subbox.settings({"box_enabled": 1})["enabled"] and subbox.settings({"box_enabled": True})["enabled"])
check("看不懂的換回預設、夾在範圍", subbox.settings({"box_color": "red", "box_opacity": 140, "box_padding": -3})
      == {"enabled": False, "color": "#000000", "opacity": 100, "padding": 0}
      and subbox.settings({"box_opacity": "x", "box_padding": True}) == subbox.settings({})
      and subbox.settings({"box_color": " #a0b0c0 "})["color"] == "#A0B0C0")
check("沒開就不寫欄位", subbox.style_fields({"enabled": False, "color": "#FF0000"}) == {})
check("開了寫四個欄位", subbox.style_fields({"enabled": True, "color": "#ff0000", "opacity": 50, "padding": 6})
      == {"box_enabled": True, "box_color": "#FF0000", "box_opacity": 50, "box_padding": 6})
check("說明", subbox.describe({}) == "沒有底條"
      and subbox.describe({"box_enabled": True, "box_opacity": 50}).startswith("底條 黑色（#000000）、不透明度 50%"))
check("clean_style 照樣留著底條", exporter.clean_style({"box_enabled": True})["box_enabled"] is True)
check("ASS 顏色：#RRGGBB＋不透明度 → &HAABBGGRR", subbox.ass_colour("#102030", 60) == "&H66302010"
      and subbox.ass_colour("#FFFFFF", 100) == "&H00FFFFFF" and subbox.ass_colour("#000000", 0) == "&HFF000000")

# ----- 2 -----
cues = [{"start": 0.0, "end": 2.0, "text": "字幕"}]
plain = exporter.cues_to_ass(cues, exporter.clean_style({}))
check("沒開：原樣", subbox.apply_ass(plain, {}) == plain)
st = exporter.clean_style({"box_enabled": True, "box_color": "#102030", "box_opacity": 60, "box_padding": 12})
out = subbox.apply_ass(exporter.cues_to_ass(cues, st), st)
style_line = [ln for ln in out.split("\n") if ln.startswith("Style: Default")][0]
want = [ln for ln in plain.split("\n") if ln.startswith("Style: Default")][0].split(",")
got = style_line.split(",")
check("BorderStyle 3、OutlineColour、Outline、Shadow", got[15] == "3" and got[5] == "&H66302010" and got[16] == "12"
      and got[17] == "0", style_line)
check("其他欄位不動", [g for i, g in enumerate(got) if i not in (5, 15, 16, 17)]
      == [w for i, w in enumerate(want) if i not in (5, 15, 16, 17)], f"{got} {want}")
shadowed = exporter.cues_to_ass(cues, st).replace(",1,2,0,2,", ",1,2,3,2,")
check("原本有陰影的也歸零（陰影會用 BackColour 在底條旁邊再畫一塊）",
      ",3,12,0,2," in subbox.apply_ass(shadowed, st) and ",1,2,3,2," in shadowed, shadowed[-400:])
check("Dialogue 不動", [ln for ln in out.split("\n") if ln.startswith("Dialogue")]
      == [ln for ln in plain.split("\n") if ln.startswith("Dialogue")])

# ----- 3 -----
if not shutil.which("ffmpeg"):
    print("SKIP 沒有 ffmpeg：略過真的燒")
else:
    tmp = tempfile.mkdtemp()

    def render(st, text="字幕重點", t=1.0, bg="0x208040"):
        st = exporter.clean_style(dict(st, font_size=60))
        ass = subbox.apply_ass(cueanim.animate_ass(exporter.cues_to_ass([{"start": 0.5, "end": 3.0, "text": text}], st),
                                                   st), st)
        path = os.path.join(tmp, "s.ass")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(ass)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c={bg}:size=480x270:d=4:rate=25",
                              "-vf", f"ass={path}", "-ss", str(t), "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True, cwd=tmp).stdout
        return [tuple(raw[i:i + 3]) for i in range(0, len(raw), 3)]

    def near(c, want, tol=20):
        return all(abs(a - b) <= tol for a, b in zip(c, want))

    bg = (0x20, 0x80, 0x40)
    base = render({})
    red = render({"box_enabled": True, "box_color": "#FF0000", "box_opacity": 100, "box_padding": 10})
    count = sum(1 for c in red if near(c, (255, 0, 0)))
    check("不透明紅底條：字的四周是紅的", count > 1500, str(count))
    check("離字遠的地方還是原畫面", near(red[10 * 480 + 10], bg) and near(red[269 * 480 + 5], bg))
    check("沒開：一點紅都沒有", sum(1 for c in base if near(c, (255, 0, 0))) == 0)
    half = render({"box_enabled": True, "box_color": "#000000", "box_opacity": 50, "box_padding": 10})
    mixed = sum(1 for c in half if near(c, (0x10, 0x40, 0x20), 8))
    check("半透明黑：混出一半亮的底色", mixed > 1500, str(mixed))
    rows = sorted({i // 480 for i, c in enumerate(red) if near(c, (255, 0, 0))})
    two = render({"box_enabled": True, "box_color": "#FF0000", "box_opacity": 100, "box_padding": 10},
                 text="短\n比較長的第二行")
    def width_at(img, y):
        xs = [i % 480 for i in range(y * 480, (y + 1) * 480) if near(img[i], (255, 0, 0))]
        return (max(xs) - min(xs)) if xs else 0
    two_rows = sorted({i // 480 for i, c in enumerate(two) if near(c, (255, 0, 0))})
    top, bottom = two_rows[0] + 3, two_rows[-1] - 3
    check("兩行：各自一塊（上面短的那一行底條比較窄）", 0 < width_at(two, top) < width_at(two, bottom) * 0.6,
          f"{width_at(two, top)} {width_at(two, bottom)}")
    fade = render({"box_enabled": True, "box_color": "#FF0000", "box_opacity": 100, "anim_in": "fade",
                   "anim_seconds": 1.0}, t=0.9)
    check("跟淡入一起用：底條也跟著淡入（一半時不是純紅也不是原畫面）",
          sum(1 for c in fade if near(c, (255, 0, 0))) == 0
          and sum(1 for c in fade if c[0] > 120 and c[1] < 110) > 1000)
    del rows

    # burner 兩條路都有套
    out_path = os.path.join(tmp, "out.mp4")
    box_style = exporter.clean_style({"box_enabled": True})
    with burner.burn_filter([{"start": 1.0, "end": 3.0, "text": "字"}], box_style, out_path) as flt:
        path = re.search(r"ass='(.*)'", flt).group(1).replace("\\:", ":").replace("\\\\", "\\")
        with open(path, encoding="utf-8") as fh:
            filtered = fh.read()
    check("剪後輸出順便燒（burn_filter）：有底條", ",3,10,0," in filtered)
    src = os.path.join(tmp, "src.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:size=320x180:d=2:rate=25",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", src], check=True)
    captured = []
    original = burner.subbox.apply_ass

    def spy(ass, st):
        result = original(ass, st)
        captured.append(result)
        return result

    burner.subbox.apply_ass = spy
    try:
        burner.burn_subtitles(src, [{"start": 0.2, "end": 1.5, "text": "字"}], out_path, box_style)
    finally:
        burner.subbox.apply_ass = original
    check("一鍵完成燒錄（burn_subtitles）：有底條", captured and ",3,10,0," in captured[0] and os.path.getsize(out_path) > 0)
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("字幕底條（E-13b2）規則測試全數通過。")
