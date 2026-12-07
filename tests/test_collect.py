# -*- coding: utf-8 -*-
"""
把素材收進專案資料夾（subtitle/collect.py，剪輯器 E-13a1c）：

1. 列出專案用到的檔案（主片、字幕檔、疊加、音樂、素材庫），照這個順序。
2. 計畫：外面的檔要複製到「素材」資料夾；已經在專案資料夾裡的不複製；找不到的列出來；同一個檔只算一次；
   不同的檔同名加編號；目的地已經有同名檔不覆蓋。
3. 大小合計與寫法。
4. 複製：照計畫複製，原檔不動；複製失敗的列出來、不換路徑。
5. 換路徑：所有用到的地方都換成新的那一份，不改傳進來的狀態；存成專案檔後整個資料夾搬走還打得開。
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import collect, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


tmp = tempfile.mkdtemp()
outside = os.path.join(tmp, "外面")
other = os.path.join(tmp, "別處")
proj_dir = os.path.join(tmp, "專案")
for folder in (outside, other, proj_dir):
    os.makedirs(folder)


def make(folder, name, data=b"x"):
    path = os.path.join(folder, name)
    with open(path, "wb") as fp:
        fp.write(data)
    return path


main = make(outside, "main.mp4", b"m" * 2048)
subs = make(outside, "main.srt", b"1\n")
logo_a = make(outside, "logo.png", b"aaa")
logo_b = make(other, "logo.png", b"bbbb")
song = make(outside, "song.m4a", b"s" * 100)
local = make(proj_dir, "已經在裡面.png", b"in")
gone = os.path.join(outside, "不見了.mp3")
project_path = os.path.join(proj_dir, "作品.srtproj")

state = project.new_state()
state.update(media=main, subtitles=subs, cues=[{"start": 0.0, "end": 1.0, "text": "嗨"}],
             bin=[main, logo_a, gone, local])
state["tracks"] = {"overlays": [{"path": logo_a, "at": 0.0, "duration": 2.0}, {"path": logo_b, "at": 3.0, "duration": 1.0},
                                {"path": local, "at": 5.0, "duration": 1.0}],
                   "music": [{"path": song, "at": 0.0}]}

# ----- 1 -----
used = collect.used_files(state)
check("用到的檔案照順序", [w for w, _p in used] == ["主片", "字幕檔", "疊加軌第 1 段", "疊加軌第 2 段", "疊加軌第 3 段",
                                                 "音樂軌第 1 段", "素材庫第 1 個", "素材庫第 2 個", "素材庫第 3 個",
                                                 "素材庫第 4 個"], str(used))
check("沒有的不列", collect.used_files(project.new_state()) == [])

# ----- 2 -----
os.makedirs(os.path.join(proj_dir, collect.FOLDER))
existing = make(os.path.join(proj_dir, collect.FOLDER), "song.m4a", b"old")
plan = collect.plan(state, project_path)
srcs = [item["src"] for item in plan["copy"]]
check("要複製的：外面的、每個只一次", srcs == [main, subs, logo_a, logo_b, song], str(srcs))
check("已經在專案資料夾裡的不複製", plan["inside"] == [local])
check("找不到的列出來（寫哪裡用到）", plan["missing"] == [("素材庫第 3 個", gone)])
dests = [os.path.relpath(item["dest"], proj_dir) for item in plan["copy"]]
check("同名加編號、已經有的不覆蓋", dests == [os.path.join(collect.FOLDER, n) for n in
                                     ("main.mp4", "main.srt", "logo.png", "logo (2).png", "song (2).m4a")], str(dests))
check("寫第一次用到的地方", [i["where"] for i in plan["copy"]] == ["主片", "字幕檔", "疊加軌第 1 段", "疊加軌第 2 段",
                                                              "音樂軌第 1 段"])
check("在裡面判斷不會被同名前綴騙到", not collect.inside(os.path.join(tmp, "專案2", "x"), proj_dir)
      and collect.inside(os.path.join(proj_dir, "a", "b"), proj_dir) and not collect.inside(proj_dir, proj_dir))

# ----- 3 -----
check("大小合計", collect.total_size(plan) == 2048 + 2 + 3 + 4 + 100)
check("大小寫法", collect.size_label(512) == "512 B" and collect.size_label(2048) == "2.0 KB"
      and collect.size_label(5 * 1024 ** 2) == "5.0 MB" and collect.size_label(3 * 1024 ** 4) == "3072.0 GB")

# ----- 4 -----


def flaky(src, dst):
    if src == logo_b:
        raise OSError("磁碟滿了")
    shutil.copy2(src, dst)


mapping, failed = collect.copy_files(plan, copier=flaky)
check("複製了四個、失敗的列出來", len(mapping) == 4 and failed == [(logo_b, "磁碟滿了")], str(failed))
check("複製的內容一樣、原檔不動", open(os.path.join(proj_dir, collect.FOLDER, "main.mp4"), "rb").read() == b"m" * 2048
      and os.path.isfile(main) and open(existing, "rb").read() == b"old")

# ----- 5 -----
new = collect.retarget(state, mapping)
folder = os.path.join(proj_dir, collect.FOLDER)
check("主片、字幕檔換了", new["media"] == os.path.join(folder, "main.mp4") and new["subtitles"] == os.path.join(folder, "main.srt"))
check("素材軌換了；失敗的、本來在裡面的不換",
      [i["path"] for i in new["tracks"]["overlays"]] == [os.path.join(folder, "logo.png"), logo_b, local]
      and new["tracks"]["music"][0]["path"] == os.path.join(folder, "song (2).m4a"))
check("素材庫換了；找不到的不動", new["bin"] == [os.path.join(folder, "main.mp4"), os.path.join(folder, "logo.png"), gone, local])
check("不改傳進來的", state["media"] == main and state["tracks"]["overlays"][0]["path"] == logo_a)
check("其他欄位照舊", new["cues"] == state["cues"] and new["tracks"]["overlays"][1]["at"] == 3.0)
new["tracks"]["overlays"] = [new["tracks"]["overlays"][0], new["tracks"]["overlays"][2]]
new["bin"] = [p for p in new["bin"] if p != gone]
project.save(new, project_path)
moved = os.path.join(tmp, "搬走", "專案")
shutil.copytree(proj_dir, moved)
shutil.rmtree(outside)
shutil.rmtree(proj_dir)
loaded, missing = project.load(os.path.join(moved, "作品.srtproj"))
check("整個資料夾搬走、原檔刪掉：還打得開、什麼都不缺", missing == [] and os.path.isfile(loaded["media"])
      and loaded["media"].startswith(moved) and all(os.path.isfile(i["path"]) for i in loaded["tracks"]["overlays"]), str(missing))

shutil.rmtree(tmp, ignore_errors=True)
print()
print("全部通過" if not failures else f"{len(failures)} 項失敗：{failures}")
sys.exit(1 if failures else 0)
