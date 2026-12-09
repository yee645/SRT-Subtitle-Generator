# -*- coding: utf-8 -*-
"""
剪輯器 E-13f1a：文字軌的核心（subtitle/texttrack.py）、assemble 認得 texts、專案檔選填 texts。

1. 檢查：沒字、太長、時間在片外、太短、位置不認得、pos 出界、數字壞掉、顏色不是 #RRGGBB、布林不是布林、
   字型名稱會弄壞 ASS、動畫不認得都拋 TextError；跟預設一樣的欄位不記、不認得的欄位留著；new_text 預設。
2. 擺放：七個位置預設的對齊與點、pos 蓋過位置、字級與邊框照畫面高等比。
3. ASS：每段一個樣式（字型、字級、顏色、粗體、邊框或底板、對齊）、\\pos 定位、時間、換行、大括號與反斜線不會
   被當成指令、超過片尾的剪掉、整段在片尾後的不寫、動畫標籤（淡入淡出、浮出用 \\move 不再寫 \\pos、彈出、打字機）。
4. assemble：normalize 收 texts、錯誤寫是文字軌第幾段、太多段；item_span／trim_item／split_item 照 at＋duration
   （分割：入場留前段、出場留後段）；apply_cuts 跟圖片疊加一樣剪；cut_preview 有 texts 與 texts_index；
   without_tracks 收 texts；複製貼上（E-13f1b）截在片尾時拿掉出場。
5. 專案檔：存了讀回來一樣、沒有文字不寫、壞的拒開、有文字沒主片拒存。
6. 真的輸出（有 ffmpeg 時）：用 libass 燒進畫面——時間內那塊亮起來、時間外沒有；文字先燒、字幕後燒；暫存 ASS 刪掉。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, cueanim, project  # noqa: E402
from subtitle import texttrack as tt  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except (tt.TextError, assemble.AssembleError, project.ProjectError) as exc:
        return str(exc)
    return None


BASE = {"text": "標題", "at": 1.0, "duration": 2.0}

# ----- 1 -----
n = tt.normalize_item(dict(BASE, text="  標題\r\n第二行  "), 10)
check("字：統一換行、去掉前後空白", n["text"] == "標題\n第二行", n)
check("跟預設一樣的不記", set(n) == {"text", "at", "duration"}, n)
n = tt.normalize_item(dict(BASE, place="center", size=8, bold=True, color="#ffffff", size_x=1), 10)
check("寫了預設值也不記、小寫顏色算一樣、不認得的留著", set(n) == {"text", "at", "duration", "size_x"}, n)
n = tt.normalize_item(dict(BASE, place="lower_left", color="#ff0000", box=True, anim_in="rise", size=12), 10)
check("跟預設不一樣的記下來（顏色大寫）", n["place"] == "lower_left" and n["color"] == "#FF0000" and n["box"] is True
      and n["anim_in"] == "rise" and n["size"] == 12.0, n)
bad = {
    "沒字": dict(BASE, text="   "), "不是字串": dict(BASE, text=3), "太長": dict(BASE, text="字" * (tt.MAX_CHARS + 1)),
    "at 在片尾": dict(BASE, at=10), "at 負的": dict(BASE, at=-1), "at 不是數字": dict(BASE, at="x"),
    "沒有 duration": {"text": "a", "at": 0}, "太短": dict(BASE, duration=0.01), "duration 無限": dict(BASE, duration=float("inf")),
    "位置不認得": dict(BASE, place="middle"), "pos 出界": dict(BASE, pos=[1.2, 0.5]), "pos 三個數": dict(BASE, pos=[0.1, 0.2, 0.3]),
    "pos 不是數字": dict(BASE, pos=["a", 0]), "字級太大": dict(BASE, size=99), "字級是布林": dict(BASE, size=True),
    "邊框太粗": dict(BASE, stroke=40), "顏色壞": dict(BASE, color="red"), "底板顏色壞": dict(BASE, box_color="#12345"),
    "粗體不是布林": dict(BASE, bold="yes"), "底板不是布林": dict(BASE, box=1), "字型有逗號": dict(BASE, font="A,B"),
    "字型有大括號": dict(BASE, font="A{"), "字型空的": dict(BASE, font=" "), "入場不認得": dict(BASE, anim_in="spin"),
    "出場不認得": dict(BASE, anim_out="rise"), "動畫長度出界": dict(BASE, anim_seconds=5),
    "不透明度出界": dict(BASE, box_opacity=101), "不是 dict": "標題",
}
for name, item in bad.items():
    message = raises(tt.normalize_item, item, 10, "文字軌第 2 段")
    check(f"不收：{name}", message is not None and (name == "不是 dict" or "文字軌第 2 段" in message), message)
check("不改原本的", BASE == {"text": "標題", "at": 1.0, "duration": 2.0})
new = tt.new_text(4, 10)
check("new_text：預設 3 秒、在 at", new == {"text": "文字", "at": 4.0, "duration": tt.DEFAULT_SECONDS}, new)
check("new_text：片尾不夠就放到片尾", tt.new_text(9, 10, "結尾")["duration"] == 1.0)
check("new_text：at 夾在片內", tt.new_text(20, 10)["at"] == round(10 - tt.MIN_SECONDS, 3)
      and tt.new_text(-3, 10)["at"] == 0.0)
check("new_text 拿到的能過 normalize", tt.normalize_item(tt.new_text(9.99, 10), 10)["duration"] >= tt.MIN_SECONDS)

# ----- 2 -----
for code, _name, align, x, y in tt.PLACES:
    box = tt.layout(dict(BASE, place=code), 1920, 1080)
    check(f"擺放：{code}", box["align"] == align and box["x"] == round(x * 1920, 1) and box["y"] == round(y * 1080, 1), box)
check("七個位置、代號不重複", len(tt.PLACES) == 7 == len(tt.PLACE))
box = tt.layout(dict(BASE, place="lower_left", pos=[0.25, 0.5]), 1000, 500)
check("pos 蓋過位置的點、對齊照位置", box["x"] == 250 and box["y"] == 250 and box["align"] == 1, box)
small, big = tt.layout(dict(BASE, size=10, stroke=6, box_padding=20), 640, 360), tt.layout(dict(BASE, size=10, stroke=6, box_padding=20), 1920, 1080)
check("字級照畫面高的百分比", small["font_px"] == 36 and big["font_px"] == 108, (small, big))
check("邊框、留邊照 1080 高等比", big["stroke_px"] == 6 and small["stroke_px"] == 2 and small["padding_px"] == round(20 / 3, 2), small)
check("描述：第一行＋位置", tt.describe(dict(BASE, text="王小明\n經理", place="lower_left")) == "王小明（左下字條）"
      and tt.describe(dict(BASE, pos=[0.1, 0.1])) == "標題（自訂位置）")

# ----- 3 -----
texts = [tt.normalize_item(dict(BASE, text="王小明\n產品經理", place="lower_left", box=True, box_color="#C03030",
                                box_opacity=80, bold=False, font="Noto Sans CJK TC"), 10),
         tt.normalize_item({"text": "{\\b1}壞 C:\\new\\N", "at": 8.0, "duration": 5.0, "color": "#FFD700"}, 10),
         tt.normalize_item({"text": "片尾後", "at": 9.98, "duration": 1.0}, 10)]
ass = tt.to_ass(texts, 1280, 720, total=9.99)
lines = ass.splitlines()
styles = [l for l in lines if l.startswith("Style:")]
events = [l for l in lines if l.startswith("Dialogue:")]
check("PlayRes 是畫面大小", "PlayResX: 1280" in lines and "PlayResY: 720" in lines)
check("每段一個樣式（短得寫不出來的那段不寫）", len(styles) == 2 and len(events) == 2, (styles, events))
s1 = styles[0].split(":", 1)[1].split(",")
check("樣式 1：字型、字級、底板、對齊", s1[0].strip() == "T1" and s1[1] == "Noto Sans CJK TC" and s1[2] == str(round(0.08 * 720))
      and s1[7] == "0" and s1[15] == "3" and s1[5] == "&H33" + "3030C0" and s1[18] == "1", s1)
s2 = styles[1].split(":", 1)[1].split(",")
check("樣式 2：粗體、黃字（ASS 是 BGR）、黑邊、正中間", s2[7] == "-1" and s2[3] == "&H0000D7FF" and s2[15] == "1"
      and s2[16] == str(round(3 * 720 / 1080)) and s2[18] == "5", s2)
check("時間與 \\pos", events[0].startswith("Dialogue: 0,0:00:01.00,0:00:03.00,T1,") and "{\\pos(77,576)}" in events[0], events[0])
check("換行換成 \\N", events[0].endswith("王小明\\N產品經理"), events[0])
body2 = events[1].split(",", 9)[9]
check("超過片尾的剪掉", ",0:00:09.99,T2," in events[1], events[1])
check("大括號不會被當標籤、反斜線不會變指令", body2.endswith("｛\\\u2060b1｝壞 C:\\\u2060new\\\u2060N")
      and body2.count("{") == 1, body2)
anim = [tt.normalize_item(dict(BASE, anim_in="rise", anim_out="fade"), 10),
        tt.normalize_item(dict(BASE, anim_in="pop", anim_out="shrink", anim_seconds=0.5), 10),
        tt.normalize_item(dict(BASE, text="打字", anim_in="type"), 10),
        tt.normalize_item(dict(BASE, anim_out="sink"), 10)]
ev = [l for l in tt.to_ass(anim, 1920, 1080).splitlines() if l.startswith("Dialogue:")]
check("浮出：\\fad＋\\move，不再寫 \\pos", "\\fad(300,300)" in ev[0] and "\\move(960,583,960,540,0,300)" in ev[0]
      and "\\pos" not in ev[0], ev[0])
check("彈出、縮小：\\t 改大小，照長度", "\\fad(500,500)" in ev[1] and "\\fscx70\\fscy70\\t(0,500,\\fscx100\\fscy100)" in ev[1]
      and "\\t(1500,2000,\\fscx70\\fscy70)" in ev[1] and "\\pos(960,540)" in ev[1], ev[1])
check("打字機：逐字 \\ko", "\\2a&HFF&" in ev[2] and "{\\ko" in ev[2] and ev[2].endswith("字"), ev[2])
check("下沉：出場的 \\move", "\\move(960,540,960,583,1700,2000)" in ev[3], ev[3])
check("沒有動畫只有 \\pos", [l for l in tt.to_ass([texts[1]], 100, 100).splitlines() if l.startswith("Dialogue")][0]
      .split(",", 9)[9].startswith("{\\pos(50,50)}"))
f = tt.frame(anim[0], 1.15)
check("預覽跟字幕動畫同一套", f == cueanim.frame({"anim_in": "rise", "anim_out": "fade"}, 1.0, 3.0, 1.15, 2), f)
check("沒有文字：空的事件", "Dialogue" not in tt.to_ass([], 640, 360))

# ----- 4 -----
MAIN = [{"path": "/tmp/a.mp4", "out": 10}]
norm = assemble.normalize({"main": MAIN, "texts": [dict(BASE, place="top")]})
check("normalize 收 texts", norm["texts"] == [dict(BASE, place="top")], norm["texts"])
check("沒有文字：空清單", assemble.normalize({"main": MAIN})["texts"] == [])
msg = raises(assemble.normalize, {"main": MAIN, "texts": [BASE, dict(BASE, color="x")]})
check("錯誤寫文字軌第幾段", msg is not None and "文字軌第 2 段" in msg, msg)
msg = raises(assemble.normalize, {"main": MAIN, "texts": [BASE] * (tt.MAX_TEXTS + 1)})
check("太多段", msg is not None and "太多" in msg, msg)
check("跨度：at＋duration、片尾剪掉", assemble.item_span("texts", BASE, 10) == (1.0, 3.0)
      and assemble.item_span("texts", dict(BASE, at=9), 10) == (9.0, 10.0))
check("能修頭尾", assemble.trimmable_edges("texts", BASE) == ("start", "end"))
t = assemble.trim_item("texts", BASE, "start", 2.0, 10)
check("修頭：尾巴不動", t["at"] == 2.0 and t["duration"] == 1.0 and "in" not in t, t)
t = assemble.trim_item("texts", BASE, "end", 20, 10)
check("修尾：最多到片尾", t["duration"] == 9.0 and "out" not in t, t)
head, tail = assemble.split_item("texts", dict(BASE, anim_in="fade", anim_out="sink"), 2.0, 10)
check("分割：前後兩段", (head["at"], head["duration"], tail["at"], tail["duration"]) == (1.0, 1.0, 2.0, 1.0), (head, tail))
check("分割：入場留前段、出場留後段", head.get("anim_in") == "fade" and "anim_out" not in head
      and tail.get("anim_out") == "sink" and "anim_in" not in tail, (head, tail))
check("分割：文字與位置兩段都留", head["text"] == tail["text"] == "標題")
timeline = {"main": MAIN, "texts": [dict(BASE, at=1.0, duration=4.0), dict(BASE, text="剪掉", at=2.2, duration=0.5)]}
cut = assemble.apply_cuts(timeline, [(0.0, 2.0), (3.0, 10.0)])
check("剪點：剪掉的地方裁掉、頭尾相接的接回一段、整段在剪掉的地方就拿掉",
      [(x["text"], x["at"], x["duration"]) for x in cut["texts"]] == [("標題", 1.0, 3.0)], cut["texts"])
check("剪點：沒有文字的時間軸不多出 texts", "texts" not in assemble.apply_cuts({"main": MAIN}, [(0.0, 5.0)]))
preview = assemble.cut_preview(timeline, [(0.0, 2.0), (3.0, 10.0)])
check("剪後檢視：texts 與 texts_index", preview["texts"] == [(1.0, 4.0, "標題（正中間）")] and preview["texts_index"] == [0],
      preview.get("texts"))
off = assemble.without_tracks({"main": MAIN, "texts": [BASE], "overlays": []}, ["texts"])
check("隱藏文字軌", off["texts"] == [])
check("軌道名單先不放 texts（介面 E-13f1b 再認）", "texts" not in assemble.TRACK_KINDS and "texts" in assemble.EDIT_KINDS)
from subtitle import trackpaste  # noqa: E402
pasted = trackpaste.paste_item("texts", dict(BASE, anim_in="fade", anim_out="sink"), 9.0, 10)
check("貼上（E-13f1b）：截在片尾、截斷的地方不演出場", pasted["at"] == 9.0 and pasted["duration"] == 1.0
      and "anim_out" not in pasted and pasted["anim_in"] == "fade", pasted)
pasted = trackpaste.paste_item("texts", dict(BASE, anim_out="sink"), 2.0, 10)
check("貼上：放得下就整段照抄", pasted == dict(BASE, at=2.0, anim_out="sink"), pasted)
check("all_paths 不找文字的檔案", assemble.all_paths(assemble.normalize(timeline)) == ["/tmp/a.mp4"])

# ----- 5 -----
work = tempfile.mkdtemp(prefix="texttrack-")
try:
    media = os.path.join(work, "a.mp4")
    open(media, "wb").close()
    state = project.new_state()
    state.update(media=media, texts=[dict(BASE, place="lower_left", box=True)])
    path = os.path.join(work, "p.srtproj")
    project.save(state, path)
    doc = json.load(open(path, encoding="utf-8"))
    check("存在最上層的 texts，tracks 沒動", doc["texts"] == [dict(BASE, place="lower_left", box=True)]
          and set(doc["tracks"]) == {"overlays", "music"} and doc["version"] == project.VERSION, doc.get("texts"))
    back, missing = project.load(path)
    check("讀回來一樣", back["texts"] == state["texts"] and not missing, back.get("texts"))
    state2 = project.new_state()
    state2.update(media=media)
    project.save(state2, path)
    check("沒有文字不寫", "texts" not in json.load(open(path, encoding="utf-8")))
    doc["texts"] = [dict(BASE, color="red")]
    json.dump(doc, open(path, "w", encoding="utf-8"))
    msg = raises(project.load, path)
    check("壞的文字拒開", msg is not None and "文字軌" in msg, msg)
    doc["texts"] = "x"
    json.dump(doc, open(path, "w", encoding="utf-8"))
    check("不是清單拒開", raises(project.load, path) is not None)
    msg = raises(project.normalize_state, dict(project.new_state(), texts=[BASE]))
    check("有文字沒主片", msg is not None and "沒有主片" in msg, msg)
finally:
    shutil.rmtree(work, ignore_errors=True)

# ----- 6 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    work = tempfile.mkdtemp(prefix="texttrack-burn-")
    try:
        base = os.path.join(work, "base.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=3",
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "3", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", base], check=True)
        out = os.path.join(work, "out.mp4")
        # 白色底板（不透明）在左上：時間內那一塊變白，時間外黑的
        block = {"text": "■■", "at": 1.0, "duration": 1.0, "place": "upper_left", "box": True,
                 "box_color": "#FFFFFF", "box_opacity": 100, "color": "#FFFFFF", "size": 20, "box_padding": 30}
        assemble.render({"main": [{"path": base, "out": 3}], "texts": [block]}, out)

        def gray(seconds):
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(seconds), "-i", out, "-frames:v", "1",
                                  "-vf", "crop=20:20:30:20,scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                                 capture_output=True, check=True).stdout
            return raw[0] if raw else -1

        before, during, after = gray(0.5), gray(1.5), gray(2.5)
        check("真的燒進畫面：時間內那一塊亮", during > 200, during)
        check("時間外沒有", before < 40 and after < 40, (before, after))
        check("暫存 ASS 刪掉、沒有留下半支檔", sorted(os.listdir(work)) == ["base.mp4", "out.mp4"], os.listdir(work))
        seen = {}
        real = assemble._run_render

        def spy(timeline, output_path, progress_cb, media, canvas, duck, burn, spec=None):
            seen["burn"] = burn
            seen["files"] = [n for n in os.listdir(work) if n.endswith(".ass")]
            return {"output": output_path}

        assemble._run_render = spy
        try:
            assemble.render({"main": [{"path": base, "out": 3}], "texts": [block]}, out,
                            burn_cues=[{"start": 0, "end": 1, "text": "字幕"}])
        finally:
            assemble._run_render = real
        parts = (seen.get("burn") or "").split(",")
        check("文字先燒、字幕後燒（字幕壓在上面）", len(parts) == 2 and ".texts.ass" in parts[0]
              and ".texts.ass" not in parts[1], seen.get("burn"))
        check("兩份暫存 ASS 輸出時都在、結束後都刪掉", len(seen.get("files") or []) == 2
              and not [n for n in os.listdir(work) if n.endswith(".ass")], seen)
        assemble._run_render = spy
        try:
            assemble.render({"main": [{"path": base, "out": 3}]}, out)
        finally:
            assemble._run_render = real
        check("沒有文字也沒有字幕：不燒", seen["burn"] is None, seen)
    finally:
        shutil.rmtree(work, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("文字軌（E-13f1a）核心測試全數通過。")
