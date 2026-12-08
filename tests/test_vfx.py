# -*- coding: utf-8 -*-
"""
剪輯器 E-13e1：畫面特效（subtitle/vfx.py）與輸出（assemble 每段素材照它加濾鏡）。

1. 規則：整理成固定順序、同一種只能一項、強度 1～100、開關只認 True／False、不認得的種類或欄位拋錯；
   changes 開著的不寫 on；describe；with_effect／without_effect。
2. 濾鏡：每一種的參數照強度算；關掉的不套；模糊半徑照畫面高換算。
3. 時間軸：assemble.normalize 收主軌與疊加的 effects、不合理講是哪一段；專案存主片的特效、舊專案照舊。
4. 真的輸出（ffmpeg）量畫面：
   * 黑白：顏色拿掉（R≈G≈B）；強度 50 留一半的顏色。懷舊：R>G>B。冷色：藍比原本多、紅比原本少；暖色反過來。
   * 高對比：亮的更亮、暗的更暗。模糊：黑白分界變糊。暈影：角落比中間暗、中間跟原本一樣。
   * 銳利：分界兩邊的反差變大。關掉：跟沒套一樣。
   * 有黑邊時：模糊與暈影照縮好的畫面算——黑邊還是黑的、畫面角落才變暗。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, project, vfx  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, words):
    try:
        fn()
    except (vfx.VfxError, assemble.AssembleError, project.ProjectError) as exc:
        return all(w in str(exc) for w in words)
    return False


# ----- 1 -----
check("空的", vfx.normalize(None) == [] and vfx.normalize([]) == [])
got = vfx.normalize([{"kind": "sharpen"}, {"kind": "mono", "amount": 40.4, "on": False}, {"kind": "blur", "amount": 7}])
check("照 KINDS 順序、補預設、強度取整", got == [{"kind": "mono", "amount": 40, "on": False},
                                       {"kind": "blur", "amount": 7, "on": True},
                                       {"kind": "sharpen", "amount": 50, "on": True}], got)
check("不改原本的", vfx.normalize(got) == got and got[0]["amount"] == 40)
check("同一種重複：拋錯講是哪一種", raises(lambda: vfx.normalize([{"kind": "mono"}, {"kind": "mono"}]), ["黑白", "重複"]))
check("不認得的種類", raises(lambda: vfx.normalize([{"kind": "glow"}]), ["第 1 項", "glow"]))
check("不認得的欄位", raises(lambda: vfx.normalize([{"kind": "mono", "speed": 1}]), ["speed"]))
check("強度 0、101 不行", raises(lambda: vfx.normalize([{"kind": "blur", "amount": 0}]), ["模糊", "1～100"])
      and raises(lambda: vfx.normalize([{"kind": "blur", "amount": 101}]), ["1～100"]))
check("強度不是數字（含 True、NaN）", raises(lambda: vfx.normalize([{"kind": "blur", "amount": "5"}]), ["不是數字"])
      and raises(lambda: vfx.normalize([{"kind": "blur", "amount": True}]), ["不是數字"])
      and raises(lambda: vfx.normalize([{"kind": "blur", "amount": float("nan")}]), ["不是數字"]))
check("開關只認 True／False", raises(lambda: vfx.normalize([{"kind": "mono", "on": "false"}]), ["開關"]))
check("不是清單、項目不是 dict", raises(lambda: vfx.normalize({"kind": "mono"}), ["清單"])
      and raises(lambda: vfx.normalize(["mono"]), ["第 1 項", "dict"]))
check("changes：開著的不寫 on、關掉的寫 on False", vfx.changes(got) == [
    {"kind": "mono", "amount": 40, "on": False}, {"kind": "blur", "amount": 7}, {"kind": "sharpen", "amount": 50}])
check("active 只留開著的", [i["kind"] for i in vfx.active(got)] == ["blur", "sharpen"])
check("describe", vfx.describe(got) == "模糊 7%、銳利 50%（1 項關著）" and vfx.describe([]) == ""
      and vfx.describe([{"kind": "mono", "on": False}]) == "1 項關著", vfx.describe(got))
fx = vfx.with_effect([], "vignette")
check("with_effect：新加的用預設", fx == [{"kind": "vignette", "amount": 50, "on": True}])
fx = vfx.with_effect(fx, "mono", amount=30)
fx = vfx.with_effect(fx, "vignette", on=False)
check("with_effect：改強度、關掉，其他留著、照順序", fx == [{"kind": "mono", "amount": 30, "on": True},
                                                {"kind": "vignette", "amount": 50, "on": False}], fx)
check("with_effect：強度不合理照樣拋錯", raises(lambda: vfx.with_effect(fx, "mono", amount=0), ["1～100"])
      and raises(lambda: vfx.with_effect(fx, "glow"), ["glow"]))
check("without_effect", vfx.without_effect(fx, "mono") == [{"kind": "vignette", "amount": 50, "on": False}])
check("每一種都有名稱、提示、預設強度", set(vfx.KINDS) == set(vfx.TIPS) == set(vfx.DEFAULT_AMOUNT)
      and all(1 <= v <= 100 for v in vfx.DEFAULT_AMOUNT.values()))

# ----- 2 -----


def one(kind, amount, height=1080):
    return vfx.filters([{"kind": kind, "amount": amount}], height)


check("黑白", one("mono", 100) == ["hue=s=0"] and one("mono", 25) == ["hue=s=0.75"])
check("懷舊 100：整個換成 sepia 矩陣", one("sepia", 100) == [
    "colorchannelmixer=rr=0.393:rg=0.769:rb=0.189:gr=0.349:gg=0.686:gb=0.168:br=0.272:bg=0.534:bb=0.131"])
check("懷舊 50：原色與矩陣各半", one("sepia", 50)[0].startswith("colorchannelmixer=rr=0.6965:rg=0.3845:"), one("sepia", 50))
check("冷色、暖色", one("cool", 100) == ["colorchannelmixer=rr=0.8:bb=1.2"]
      and one("warm", 50) == ["colorchannelmixer=rr=1.1:bb=0.9"])
check("高對比", one("punch", 100) == ["eq=contrast=1.6:saturation=1.5"])
check("模糊照畫面高", one("blur", 100) == ["gblur=sigma=32.4"] and one("blur", 50, 720) == ["gblur=sigma=10.8"])
check("暈影", one("vignette", 100) == ["vignette=angle=1.0472"])
check("銳利", one("sharpen", 25) == ["unsharp=5:5:0.5:5:5:0"])
check("關掉的不套、照順序", vfx.filters([{"kind": "vignette", "amount": 50}, {"kind": "mono", "on": False},
                                     {"kind": "warm", "amount": 50}]) == ["colorchannelmixer=rr=1.1:bb=0.9",
                                                                          "vignette=angle=0.5236"])

# ----- 3 -----
tl = assemble.normalize({"main": [{"path": "a.mp4", "in": 0, "out": 2,
                                   "effects": [{"kind": "blur", "amount": 20}, {"kind": "mono", "on": False}]}],
                         "overlays": [{"path": "b.png", "at": 0, "duration": 1, "rect": [0, 0, 0.5, 0.5],
                                       "effects": [{"kind": "sepia"}]}]})
check("時間軸收主軌與疊加的特效（整理過）", tl["main"][0]["effects"] == [{"kind": "mono", "amount": 100, "on": False},
                                                         {"kind": "blur", "amount": 20}]
      and tl["overlays"][0]["effects"] == [{"kind": "sepia", "amount": 80}], tl["main"][0])
check("沒有特效：不寫（跟以前的時間軸一模一樣）",
      "effects" not in assemble.normalize({"main": [{"path": "a.mp4", "in": 0, "out": 2, "effects": []}]})["main"][0])
check("不合理：講是哪一段", raises(lambda: assemble.normalize(
    {"main": [{"path": "a.mp4", "in": 0, "out": 2}, {"path": "a.mp4", "in": 0, "out": 2,
                                                       "effects": [{"kind": "blur", "amount": 0}]}]}),
    ["第 2 段", "模糊", "1～100"]))
cmd = " ".join(assemble.build_command(tl, "out.mp4", {"a.mp4": {"video": True, "audio": False}}, canvas=(640, 360, 30)))
check("指令：縮放之後、補黑邊之前，照輸出高換算", "scale=640:360:force_original_aspect_ratio=decrease,gblur=sigma=2.16,pad=640"
      in cmd and "colorchannelmixer=rr=0.5144:" in cmd and "hue=s=0" not in cmd, cmd[:600])

state = project.new_state()
state["media"] = "/v/a.mp4"
state["effects"] = [{"kind": "vignette", "amount": 40}, {"kind": "mono"}]
norm = project.normalize_state(state)
check("專案：整理後存下", norm["effects"] == [{"kind": "mono", "amount": 100}, {"kind": "vignette", "amount": 40}])
tmp = tempfile.mkdtemp()
doc = project.to_document(state, os.path.join(tmp, "p.srtproj"))
check("專案檔：寫在主片底下", doc["media"]["effects"] == norm["effects"], doc["media"])
back = project.normalize_state(project.from_document(doc, os.path.join(tmp, "p.srtproj"))[0])
check("專案檔讀回來一樣", back.get("effects") == norm["effects"], back.get("effects"))
plain = project.new_state()
plain["media"] = "/v/a.mp4"
check("沒有特效：不寫（舊專案、舊程式照舊）", "effects" not in project.normalize_state(plain)
      and "effects" not in project.to_document(plain, os.path.join(tmp, "p.srtproj"))["media"])
bad = dict(state, effects=[{"kind": "mono", "amount": 300}])
check("專案裡不合理：拋錯講主片的畫面特效", raises(lambda: project.normalize_state(bad), ["主片的畫面特效", "1～100"]))
check("有特效沒主片：拋錯", raises(lambda: project.normalize_state(dict(state, media="")), ["沒有主片"]))

# ----- 4 -----
if not shutil.which("ffmpeg"):
    print("SKIP 沒有 ffmpeg：略過真的輸出")
else:
    W, H = 320, 180

    def make(path, source):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, "-t", "1", "-r", "25",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv444p", "-crf", "0", path], check=True)

    color = os.path.join(tmp, "color.mp4")
    make(color, f"color=c=0xC06030:size={W}x{H}")
    # 左半黑、右半白（模糊、銳利看分界）；中間一條灰（高對比看亮暗）
    edges = os.path.join(tmp, "edges.mp4")
    make(edges, f"color=c=black:size={W}x{H},drawbox=x={W // 2}:y=0:w={W // 2}:h={H}:color=white:t=fill,"
                f"drawbox=x=0:y={H - 30}:w={W // 4}:h=30:color=0x404040:t=fill,"
                f"drawbox=x={W // 4}:y={H - 30}:w={W // 4}:h=30:color=0xB0B0B0:t=fill")
    gray = os.path.join(tmp, "gray.mp4")
    make(gray, f"color=c=0x909090:size={W}x{H}")

    def render(src, effects, size=(W, H)):
        out = os.path.join(tmp, "out.mp4")
        timeline = {"width": size[0], "height": size[1], "fps": 25,
                    "main": [{"path": src, "in": 0, "out": 1, **({"effects": effects} if effects is not None else {})}]}
        assemble.render(assemble.normalize(timeline), out)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", out, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        return raw, size

    def px(frame, x, y):
        raw, (w, _h) = frame
        i = (y * w + x) * 3
        return raw[i], raw[i + 1], raw[i + 2]

    base = render(color, None)
    r0, g0, b0 = px(base, W // 2, H // 2)
    check("（準備）原本是橘紅色", r0 > 150 and g0 < 120 and b0 < 80, (r0, g0, b0))
    r, g, b = px(render(color, [{"kind": "mono"}]), W // 2, H // 2)
    check("黑白：R≈G≈B", max(r, g, b) - min(r, g, b) <= 4, (r, g, b))
    r, g, b = px(render(color, [{"kind": "mono", "amount": 50}]), W // 2, H // 2)
    check("黑白 50：還留一些顏色、比原本淡", 20 < r - b < (r0 - b0) - 20, (r, g, b))
    r, g, b = px(render(gray, [{"kind": "sepia", "amount": 100}]), W // 2, H // 2)
    check("懷舊：灰變褐色 R>G>B", r > g + 10 and g > b + 15, (r, g, b))
    gr = px(render(gray, None), W // 2, H // 2)
    r, g, b = px(render(gray, [{"kind": "cool", "amount": 100}]), W // 2, H // 2)
    check("冷色：藍多、紅少", b > gr[2] + 15 and r < gr[0] - 15, (r, g, b, gr))
    r, g, b = px(render(gray, [{"kind": "warm", "amount": 100}]), W // 2, H // 2)
    check("暖色：紅多、藍少", r > gr[0] + 15 and b < gr[2] - 15, (r, g, b, gr))
    orig = render(edges, None)
    punch = render(edges, [{"kind": "punch", "amount": 100}])
    dark0, light0 = px(orig, W // 8, H - 15)[0], px(orig, 3 * W // 8, H - 15)[0]
    dark1, light1 = px(punch, W // 8, H - 15)[0], px(punch, 3 * W // 8, H - 15)[0]
    check("高對比：暗的更暗、亮的更亮", dark1 < dark0 - 10 and light1 > light0 + 10, (dark0, light0, dark1, light1))
    blur = render(edges, [{"kind": "blur", "amount": 100}])
    left, right = px(blur, W // 2 - 3, H // 3)[0], px(blur, W // 2 + 2, H // 3)[0]
    check("（準備）原本分界很利", px(orig, W // 2 - 3, H // 3)[0] < 20 and px(orig, W // 2 + 2, H // 3)[0] > 235)
    check("模糊：分界兩邊混在一起", 40 < left < 200 and 60 < right < 220, (left, right))
    check("模糊：離分界遠的地方還是黑、白", px(blur, 10, H // 3)[0] < 20 and px(blur, W - 10, H // 3)[0] > 235)
    vig = render(gray, [{"kind": "vignette", "amount": 100}])
    corner, middle = px(vig, 2, 2)[0], px(vig, W // 2, H // 2)[0]
    check("暈影：角落比中間暗很多、中間不變", corner < middle - 50 and abs(middle - gr[0]) <= 6, (corner, middle, gr))
    sharp = render(edges, [{"kind": "sharpen", "amount": 100}])
    a, b2 = px(sharp, W // 4 - 2, H - 15)[0], px(sharp, W // 4 + 1, H - 15)[0]
    a0, b0_ = px(orig, W // 4 - 2, H - 15)[0], px(orig, W // 4 + 1, H - 15)[0]
    check("銳利：灰階分界兩邊的反差變大", (b2 - a) > (b0_ - a0) + 15, (a0, b0_, a, b2))
    off = render(color, [{"kind": "mono", "on": False}, {"kind": "blur", "on": False}])
    check("全部關掉：跟沒套一樣", abs(px(off, W // 2, H // 2)[0] - r0) <= 2 and abs(px(off, W // 2, H // 2)[2] - b0) <= 2)
    # 4:3 的灰放進 16:9：左右補黑邊；暈影照縮好的畫面算——黑邊還是黑、畫面的角落才暗
    box = os.path.join(tmp, "box.mp4")
    make(box, "color=c=0x909090:size=240x180")
    pad = render(box, [{"kind": "vignette", "amount": 100}, {"kind": "blur", "amount": 10}])
    inner_left = (W - 240) // 2
    check("有黑邊：黑邊還是黑的（模糊沒把畫面糊出去）", max(px(pad, 5, H // 2)) < 12, px(pad, 5, H // 2))
    check("有黑邊：畫面自己的角落變暗、中間不變", px(pad, inner_left + 4, 4)[0] < px(pad, W // 2, H // 2)[0] - 40
          and abs(px(pad, W // 2, H // 2)[0] - gr[0]) <= 8, (px(pad, inner_left + 4, 4), px(pad, W // 2, H // 2)))

shutil.rmtree(tmp, ignore_errors=True)
print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("畫面特效（E-13e1）規則與輸出測試全數通過。")
