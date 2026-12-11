# -*- coding: utf-8 -*-
"""
剪輯器 E-13g7：主片縮放的中心可以選（assemble.ZOOM_ANCHORS、zoom_filters 的 anchor、project 的 zoom_anchor）。

1. 九個位置；不認得、沒給是中間。
2. 濾鏡：中間跟以前一模一樣；其他位置裁的地方是多出來的寬高乘上那個比例。
3. 時間軸整理：中間不寫、其他留著、不認得拋錯；剪點切段照帶。
4. 專案：中間不寫、其他存得回來、不認得拋錯。
5. 真的輸出（有 ffmpeg 時）：往左上放大 2 倍，左上角那一點不動、白方塊離左上角的距離變兩倍。
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def error_of(fn, *a, **k):
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


keys = [{"t": 0.0, "v": 1.0, "ease": "linear"}, {"t": 2.0, "v": 2.0, "ease": "linear"}]

# ----- 1 -----
check("九個位置", len(assemble.ZOOM_ANCHORS) == 9 and assemble.ZOOM_ANCHOR_POINTS["center"] == (0.5, 0.5)
      and assemble.ZOOM_ANCHOR_POINTS["bottom_right"] == (1.0, 1.0))
check("不認得、沒給是中間", assemble.zoom_anchor({}) == (0.5, 0.5) and assemble.zoom_anchor({"zoom_anchor": "x"}) == (0.5, 0.5)
      and assemble.zoom_anchor(None) == (0.5, 0.5))
check("左上", assemble.zoom_anchor({"zoom_anchor": "top_left"}) == (0.0, 0.0))

# ----- 2 -----
old = assemble.zoom_filters(keys, 320, 180)
check("中間跟以前一模一樣", assemble.zoom_filters(keys, 320, 180, (0.5, 0.5)) == old and "-320)/2" in old[1]
      and "-180)/2" in old[1])
tl_ = assemble.zoom_filters(keys, 320, 180, (0.0, 0.0))[1]
check("左上：裁的位置是 0 倍", "-320)*0'" in tl_ and "-180)*0'" in tl_, tl_)
br = assemble.zoom_filters(keys, 320, 180, (1.0, 1.0))[1]
check("右下：裁的位置是 1 倍", "-320)*1'" in br and "-180)*1'" in br, br)

# ----- 3 -----
clip = {"path": "a.mp4", "in": 0.0, "out": 4.0, "keys": {"zoom": keys}}
check("中間不寫", "zoom_anchor" not in assemble.normalize({"main": [dict(clip, zoom_anchor="center")]})["main"][0])
check("其他留著", assemble.normalize({"main": [dict(clip, zoom_anchor="left")]})["main"][0]["zoom_anchor"] == "left")
check("不認得拋錯", isinstance(error_of(assemble.normalize, {"main": [dict(clip, zoom_anchor="上面一點")]}),
                           assemble.AssembleError))
cut = assemble.apply_cuts(assemble.normalize({"main": [dict(clip, zoom_anchor="top")]}), [(0.0, 1.0), (2.0, 3.0)])
check("剪點切段照帶", [c.get("zoom_anchor") for c in cut["main"]] == ["top", "top"], str(cut["main"]))

# ----- 4 -----
state = dict(project.new_state(), media="a.mp4")
check("專案：中間不寫", "zoom_anchor" not in project.normalize_state(dict(state, zoom_anchor="center")))
check("專案：其他留著", project.normalize_state(dict(state, zoom_anchor="bottom"))["zoom_anchor"] == "bottom")
check("專案：不認得拋錯", isinstance(error_of(project.normalize_state, dict(state, zoom_anchor=3)), project.ProjectError))
check("專案：沒有主片不能有縮放中心", isinstance(error_of(project.normalize_state,
                                                 dict(project.new_state(), zoom_anchor="top")), project.ProjectError))
tmp = tempfile.mkdtemp()
path = os.path.join(tmp, "專案.srtproj")
doc = project.to_document(dict(state, zoom_anchor="right"), path)
check("存進檔案、讀回來", doc["media"].get("zoom_anchor") == "right"
      and project.from_document(doc, path)[0].get("zoom_anchor") == "right")
check("中間：檔案裡沒有", "zoom_anchor" not in project.to_document(state, path)["media"])
shutil.rmtree(tmp, ignore_errors=True)

# ----- 5 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()
    src = os.path.join(tmp, "base.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=black:size=320x180:rate=30,drawbox=x=40:y=30:w=10:h=10:c=white:t=fill", "-t", "1",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", src], check=True)
    out = os.path.join(tmp, "out.mp4")
    two = [{"t": 0.0, "v": 2.0, "ease": "linear"}]
    assemble.render({"main": [{"path": src, "out": 1.0, "keys": {"zoom": two}, "zoom_anchor": "top_left"}]}, out)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", out, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "gray", "pipe:1"], capture_output=True, check=True).stdout
    xs = [x for x in range(320) if raw[(30 * 2 + 10) * 320 + x] > 128]
    check("往左上放大 2 倍：白方塊從 x=80 開始、寬 20（原本 40、10）", xs and abs(xs[0] - 80) <= 2
          and abs(len(xs) - 20) <= 3, str(xs[:3] + xs[-1:]))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("縮放中心（E-13g7）核心測試全數通過。")
