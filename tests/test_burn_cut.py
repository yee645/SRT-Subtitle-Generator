# -*- coding: utf-8 -*-
"""
E-11a：剪好的影片順便燒字幕（核心）。真的跑 ffmpeg、量畫面亮度：
1. burner.burn_filter：沒有字幕（或全是空白）交出 None；有字幕交出 ass 濾鏡，暫存 ASS 放輸出檔旁邊、離開就刪。
2. jumpcut 的濾鏡圖：沒給 video_tail 跟原本一字不差；給了接在 concat 後面；沒有畫面時不加。
3. cutmarks.render 帶 burn_style：字幕照剪後時間出現在畫面上；不帶照舊（畫面沒字）。
4. assemble.render 帶 burn_cues：同上；燒字幕在淡入淡出之前（淡出時字幕跟著暗）。
5. 輸出資料夾沒有留下暫存 ASS。
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, burner, cutmarks, jumpcut  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 2. 濾鏡圖（不用 ffmpeg） -----
keep = [(0.0, 2.0), (4.0, 6.0)]
plain = jumpcut._build_filter_complex(keep, True, True)
check("沒給 video_tail：跟原本一字不差（None 與省略一樣）", jumpcut._build_filter_complex(keep, True, True, None) == plain)
check("原本的結尾是 [vout][aout]", plain[0].endswith("concat=n=2:v=1:a=1[vout][aout]"), plain[0])
tailed, maps = jumpcut._build_filter_complex(keep, True, True, "ass='x.ass'")
check("給了 video_tail：concat 先出 [vcat]、再套濾鏡出 [vout]",
      tailed.endswith("concat=n=2:v=1:a=1[vcat][aout];[vcat]ass='x.ass'[vout]"), tailed)
check("map 照舊是 [vout]／[aout]", maps == ["-map", "[vout]", "-map", "[aout]"])
audio_only = jumpcut._build_filter_complex(keep, False, True, "ass='x.ass'")[0]
check("沒有畫面：不加燒字幕濾鏡", "ass=" not in audio_only and audio_only.endswith("[aout]"), audio_only)

if not shutil.which("ffmpeg"):
    print("SKIP 這個環境沒有 ffmpeg：略過真的輸出")
else:
    tmp = tempfile.mkdtemp()

    # ----- 1. burn_filter -----
    out = os.path.join(tmp, "out.mp4")
    with burner.burn_filter([], {}, out) as f:
        check("沒有字幕：None", f is None)
    with burner.burn_filter([{"start": 0, "end": 1, "text": "  "}], {}, out) as f:
        check("全是空白字：None（不做一個空的 ASS）", f is None)
    with burner.burn_filter([{"start": 0, "end": 1, "text": "哈囉"}], {"font_size": 30}, out) as f:
        ass = [n for n in os.listdir(tmp) if n.endswith(".ass")]
        check("有字幕：交出 ass 濾鏡", f is not None and f.startswith("ass='") and f.endswith(".ass'"), str(f))
        check("暫存 ASS 放在輸出檔旁邊、內容有那句", len(ass) == 1
              and "哈囉" in open(os.path.join(tmp, ass[0]), encoding="utf-8").read(), str(ass))
    check("離開就刪掉暫存 ASS", not [n for n in os.listdir(tmp) if n.endswith(".ass")], str(os.listdir(tmp)))
    try:
        with burner.burn_filter([{"start": 0, "end": 1, "text": "x"}], {}, out):
            raise RuntimeError("ffmpeg 失敗")
    except RuntimeError:
        pass
    check("中途出錯也會刪暫存 ASS", not [n for n in os.listdir(tmp) if n.endswith(".ass")])

    # 黑畫面 6 秒；字幕用滿格的方塊字，燒上去的地方一定有白點
    main = os.path.join(tmp, "main.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=25:d=6",
                    "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", main], check=True)
    style = {"font_size": 60, "text_color": "#FFFFFF", "position_y": 0.5}
    cues = [{"start": 0.5, "end": 1.5, "text": "████"}, {"start": 4.2, "end": 5.2, "text": "████"}]
    seams = [0.0, 0.0]
    cut, _dropped = assemble.cut_cues(cues, keep, seams)
    check("字幕照剪後時間：第二句 4.2→2.2", [(c["start"], c["end"]) for c in cut] == [(0.5, 1.5), (2.2, 3.2)], str(cut))

    def peak(path, t):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True).stdout
        return max(raw) if raw else -1

    def leftover():
        return [n for n in os.listdir(tmp) if n.endswith(".ass") or ".tmp-" in n]

    # ----- 3. cutmarks.render -----
    plan = {"keep": keep, "cut_count": 1, "cues": cut}
    burned = os.path.join(tmp, "cut_burn.mp4")
    seconds = cutmarks.render(main, plan, burned, None, style)
    check("剪後長度 4 秒", abs(seconds - 4.0) < 1e-6)
    check("照剪點輸出＋燒字幕：第一句時間有字", peak(burned, 1.0) > 200, str(peak(burned, 1.0)))
    check("第二句照剪後時間（2.6 秒）有字", peak(burned, 2.6) > 200, str(peak(burned, 2.6)))
    check("兩句之間沒有字", peak(burned, 1.9) < 40, str(peak(burned, 1.9)))
    check("長度對（剪掉 2 秒）", abs(assemble.probe_seconds(burned) - 4.0) < 0.15)
    plain_out = os.path.join(tmp, "cut_plain.mp4")
    cutmarks.render(main, plan, plain_out, None)
    check("不帶 burn_style：照舊畫面沒字", peak(plain_out, 1.0) < 40, str(peak(plain_out, 1.0)))
    check("沒有留下暫存檔", not leftover(), str(leftover()))

    # ----- 4. assemble.render -----
    tl = assemble.apply_cuts({"main": [{"path": main, "in": 0.0, "out": 6.0}], "overlays": [], "music": []}, keep)
    assemble.normalize(tl)
    multi = os.path.join(tmp, "multi_burn.mp4")
    assemble.render(tl, multi, None, None, burn_cues=cut, burn_style=style)
    check("輸出多軌＋燒字幕：第一句有字", peak(multi, 1.0) > 200, str(peak(multi, 1.0)))
    check("第二句照剪後時間有字", peak(multi, 2.6) > 200, str(peak(multi, 2.6)))
    check("兩句之間沒有字", peak(multi, 1.9) < 40, str(peak(multi, 1.9)))
    multi_plain = os.path.join(tmp, "multi_plain.mp4")
    assemble.render(tl, multi_plain, None, None)
    check("不帶 burn_cues：照舊畫面沒字", peak(multi_plain, 1.0) < 40, str(peak(multi_plain, 1.0)))
    assemble.render(tl, os.path.join(tmp, "multi_style_none.mp4"), None, None, burn_cues=cut, burn_style=None)
    check("給了字幕但樣式是 None：照預設樣式燒（不會出錯）",
          peak(os.path.join(tmp, "multi_style_none.mp4"), 1.0) > 150)
    check("沒有留下暫存檔", not leftover(), str(leftover()))
    media = {main: assemble.probe_media(main)}
    faded = dict(tl, fade_out=1.0)
    cmd = " ".join(assemble.build_command(assemble.normalize(faded), "o.mp4", media, None, None, "ass='s.ass'"))
    check("燒字幕在淡出之前（淡出時字幕跟著暗）", cmd.index("ass='s.ass'[vsub]") < cmd.index("fade=t=out"), cmd)
    check("燒字幕濾鏡只套一次", cmd.count("ass='s.ass'") == 1, cmd)
    cmd = " ".join(assemble.build_command(assemble.normalize(dict(tl)), "o.mp4", media))
    check("不燒：指令裡沒有 ass 濾鏡", "ass=" not in cmd)
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'全部通過' if not failures else f'{len(failures)} 項失敗'}")
sys.exit(1 if failures else 0)
