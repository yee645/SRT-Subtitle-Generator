# -*- coding: utf-8 -*-
"""
剪輯器 E-13g4b1：主片縮放的關鍵影格（`assemble` 主軌一段的 `keys`，專案檔 media 的 `keys`）。

1. normalize：整理、倍數夾在 1～4、超出這一段的切掉（切點補那一刻的值，不會停住）、不認得的值說清楚；沒有不記。
2. main_zoom_at：照補間；沒有關鍵影格＝1。
3. clip_keys：只取一截（剪點、切片籃）：時間從那一截的開頭算、兩端補值。
4. 指令：補黑邊之後 scale（eval=frame）＋crop 裁回畫布；沒打的照舊。
5. 剪點：apply_cuts 切開的每一片帶著挪好的關鍵影格。
6. 專案檔：存、讀回來一樣；壞的擋掉並說清楚；沒有不寫；沒有主片卻有關鍵影格擋掉。
7. 真的輸出：中間的白方塊照關鍵影格越變越大（跟 main_zoom_at 算的一樣）；第一格就放大也對。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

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
        return str(exc)
    return None


def tl(**clip):
    return {"main": [dict({"path": "a.mp4", "in": 0.0, "out": 10.0}, **clip)]}


push = {"zoom": [{"t": 4, "v": 2.0}, {"t": 0, "v": 1.0}]}

# ----- 1 -----
main = assemble.normalize(tl(keys=push))["main"][0]
check("整理：照時間排", main["keys"]["zoom"] == [{"t": 0.0, "v": 1.0, "ease": "linear"}, {"t": 4.0, "v": 2.0, "ease": "linear"}],
      str(main.get("keys")))
check("沒有：不記", "keys" not in assemble.normalize(tl())["main"][0])
check("倍數夾在 1～4", [k["v"] for k in assemble.normalize(tl(keys={"zoom": [{"t": 0, "v": 0.2}, {"t": 1, "v": 9}]}))
                      ["main"][0]["keys"]["zoom"]] == [1.0, 4.0])
long = assemble.normalize(tl(out=5.0, keys={"zoom": [{"t": 0, "v": 1.0}, {"t": 10, "v": 3.0}]}))["main"][0]["keys"]["zoom"]
check("超出這一段的切掉、切點補那一刻的值（不會停在 1 倍）", long[-1] == {"t": 5.0, "v": 2.0, "ease": "linear"}, str(long))
for bad, word in (({"x": [{"t": 0, "v": 0}]}, "x"), ({"zoom": "abc"}, "清單"), ([1], "{值")):
    err = error_of(assemble.normalize, tl(keys=bad))
    check(f"擋掉並說清楚：{str(bad)[:20]}", err is not None and "主軌第 1 段的關鍵影格" in err and word in err, err)

# ----- 2 -----
clip = {"path": "a.mp4", "in": 0.0, "out": 10.0, "keys": push}
check("倍數照補間", assemble.main_zoom_at(clip, 2.0) == 1.5 and assemble.main_zoom_at(clip, 9) == 2.0)
check("沒有關鍵影格＝1", assemble.main_zoom_at({"path": "a.mp4"}, 3) == 1.0)
check("壞的關鍵影格當沒有", assemble.main_zoom_at({"keys": {"zoom": "x"}}, 3) == 1.0
      and assemble.track_keys_safe("main", {"keys": [1]}) == {})

# ----- 3 -----
part = assemble.clip_keys(clip, 1.0, 2.0)["zoom"]
check("一截：從那一截開頭算、兩端補值", part == [{"t": 0.0, "v": 1.25, "ease": "linear"}, {"t": 2.0, "v": 1.75, "ease": "linear"}],
      str(part))
check("一截：沒有關鍵影格＝空的", assemble.clip_keys({"path": "a.mp4"}, 1, 2) == {})

# ----- 4 -----
media = {"a.mp4": {"video": True, "audio": False}}


def graph(timeline):
    cmd = assemble.build_command(assemble.normalize(timeline), "o.mp4", media, (640, 360, 30))
    return cmd[cmd.index("-filter_complex") + 1]


g = graph(tl(keys=push))
pad = g.index("pad=640:360")
check("補黑邊之後放大（eval=frame）", "scale=w='2*trunc(640*max(1," in g and g.index(":eval=frame", pad) > pad, g)
check("裁回畫布大小、置中", "crop=w=640:h=360:x='(2*trunc(640*max(1," in g, g)
check("沒打的照舊（沒有 crop）", "crop" not in graph(tl()))

# ----- 5 -----
cut = assemble.apply_cuts(tl(keys=push), [(0.0, 1.0), (3.0, 6.0)])
k0, k1 = (c.get("keys", {}).get("zoom") for c in cut["main"])
check("剪點：第一片從 1 倍到 1.25 倍", k0 and k0[0]["v"] == 1.0 and k0[-1] == {"t": 1.0, "v": 1.25, "ease": "linear"}, str(k0))
check("剪點：第二片從 1.75 倍開始、照原本的時間推到 2 倍", k1 and k1[0] == {"t": 0.0, "v": 1.75, "ease": "linear"}
      and {"t": 1.0, "v": 2.0, "ease": "linear"} in k1, str(k1))
check("剪點：都在最後一個關鍵影格之後的一片也接得上（固定 2 倍）",
      assemble.apply_cuts(tl(keys=push), [(6.0, 8.0)])["main"][0]["keys"]["zoom"] == [{"t": 0.0, "v": 2.0, "ease": "linear"}])

# ----- 6 -----
tmp = tempfile.mkdtemp()
movie = os.path.join(tmp, "a.mp4")
open(movie, "wb").close()
state = dict(project.new_state(), media=movie, keys=push)
path = project.save(state, os.path.join(tmp, "p"))
loaded, missing = project.load(path)
check("專案檔：存、讀回來一樣", loaded.get("keys") == assemble.main_keys({"keys": push}) and not missing, str(loaded.get("keys")))
check("專案檔：沒有不寫", "keys" not in project.to_document(dict(project.new_state(), media=movie), path)["media"])
err = error_of(project.normalize_state, dict(project.new_state(), media=movie, keys={"zoom": "x"}))
check("專案檔：壞的擋掉並說清楚", err is not None and "主片的關鍵影格" in err, err)
err = error_of(project.normalize_state, dict(project.new_state(), keys=push))
check("專案檔：沒有主片卻有關鍵影格擋掉", err is not None and "沒有主片" in err, err)
shutil.rmtree(tmp, ignore_errors=True)

# ----- 7 -----
if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()

    def p(name):
        return os.path.join(tmp, name)

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=black:size=320x180:rate=30,drawbox=x=150:y=80:w=20:h=20:c=white:t=fill", "-t", "3",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p("base.mp4")], check=True)

    def white_width(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"], capture_output=True, check=True).stdout
        return sum(1 for x in range(320) if raw[90 * 320 + x] > 128)

    for name, keys in (("推近", [{"t": 0.5, "v": 1.0}, {"t": 2.0, "v": 3.0}]),
                       ("第一格就放大、再拉遠", [{"t": 0.0, "v": 3.0}, {"t": 2.0, "v": 1.0}])):
        timeline = {"main": [{"path": p("base.mp4"), "out": 3.0, "keys": {"zoom": keys}}]}
        out = p("zoom.mp4")
        assemble.render(timeline, out)
        times = (0.2, 1.0, 1.6, 2.5)
        got = [white_width(out, t) for t in times]
        want = [20 * assemble.main_zoom_at(timeline["main"][0], t) for t in times]
        check(f"真的輸出：{name}（白方塊的寬跟預覽算的一樣，差 3 像素內）",
              all(abs(a - b) <= 3 for a, b in zip(got, want)), str((got, want)))
    shutil.rmtree(tmp, ignore_errors=True)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{failures}")
    sys.exit(1)
print("主片縮放關鍵影格（E-13g4b1）核心測試全數通過。")
