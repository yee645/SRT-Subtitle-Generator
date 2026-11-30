# -*- coding: utf-8 -*-
"""
剪輯器 E-11e1：切片籃的規則（`subtitle/clipbasket.py`）。介面在 test_qt_basket.py。
1. normalize／add：時間到毫秒、夾在片長內、入出點反了自動對調、太短拒收、名字收空白；不合理的資料講清楚。
2. remove／rename／move：不改傳進來的；超出範圍不動。
3. 名字與標籤：沒取名用「片段01」；清單一行寫序號、名字、起訖、長度。
4. output_paths：「片名_段名.mp4」；Windows 不收的字元換掉；同名、資料夾已經有的加 _2；整個不剩用預設名。
5. clip_timeline／clip_cues：主片那一段帶調整；字幕平移到 0 起、跨頭尾的切掉、外面的不要、空白的不要。
6. shift（插入）：插入點之後推、跨過的變長、之前的不動。
7. 專案：存得進去、讀得回來；空的不寫；壞的講是哪一段；插入時跟著推。
8. E-11e2：直式（選填 vertical，橫式不寫）、檔名加「_直式」、清單標〔直式〕；一次加多段（跳過太短、重複的）；
   審片標記 → 段落（標記到下一個、最後一個到片尾、名字用備註）。
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import clipbasket as cb  # noqa: E402
from subtitle import insertclip, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn):
    try:
        fn()
    except cb.BasketError as exc:
        return str(exc)
    return ""


# ----- 1 -----
items, index = cb.add([], 12.34567, 3.0, "  開  場 ", duration=20)
check("入出點反了自動對調、到毫秒、名字收空白", items == [{"start": 3.0, "end": 12.346, "name": "開 場"}] and index == 0,
      str(items))
items2, index2 = cb.add(items, 18.0, 25.0, duration=20)
check("出點超過片長：夾在片尾；加在最後", items2[1] == {"start": 18.0, "end": 20.0, "name": ""} and index2 == 1, str(items2))
check("不改傳進來的", items == [{"start": 3.0, "end": 12.346, "name": "開 場"}])
check("太短拒收（講至少多長）", "太短" in raises(lambda: cb.add([], 1.0, 1.05)))
check("負的開始當 0", cb.add([], -2, 3)[0][0]["start"] == 0.0)
check("壞的資料：講第幾段", "第 2 段" in raises(lambda: cb.normalize([{"start": 0, "end": 2}, {"start": "x", "end": 3}])))
check("多了不認得的欄位：拒收", raises(lambda: cb.normalize([{"start": 0, "end": 2, "color": "red"}])))
check("名字不是文字：拒收", "名字" in raises(lambda: cb.normalize([{"start": 0, "end": 2, "name": 3}])))
check("不是清單：拒收", raises(lambda: cb.normalize({"start": 0})))
check("無限大：拒收", raises(lambda: cb.normalize([{"start": 0, "end": float("inf")}])))

# ----- 2 -----
three = [{"start": 0.0, "end": 1.0, "name": "a"}, {"start": 2.0, "end": 3.0, "name": "b"},
         {"start": 4.0, "end": 5.0, "name": "c"}]
check("remove：拿掉那一段", [x["name"] for x in cb.remove(three, 1)] == ["a", "c"])
check("remove：超出範圍不動", cb.remove(three, 9) == three)
check("rename：改名、收空白", cb.rename(three, 0, " 新  名 ")[0]["name"] == "新 名" and three[0]["name"] == "a")
check("move：往後搬", [x["name"] for x in cb.move(three, 0, 2)] == ["b", "c", "a"])
check("move：目標超出範圍夾住", [x["name"] for x in cb.move(three, 2, -5)] == ["c", "a", "b"])
check("move：不改傳進來的", [x["name"] for x in three] == ["a", "b", "c"])

# ----- 3 -----
named = [{"start": 3.0, "end": 12.3, "name": "開場"}, {"start": 65.0, "end": 70.0, "name": ""}]
check("沒取名用「片段02」", cb.display_name(named, 1) == "片段02")
check("清單一行：序號、名字、起訖、長度", cb.label(named, 0) == "01　開場　00:03.0–00:12.3（9.3 秒）", cb.label(named, 0))
check("超過一分鐘", cb.label(named, 1) == "02　片段02　01:05.0–01:10.0（5.0 秒）", cb.label(named, 1))
check("兩行（窄的面板）：名字一行、時間與長度一行", cb.label(named, 0, two_lines=True)
      == "01　開場\n　　00:03.0–00:12.3（9.3 秒）", cb.label(named, 0, two_lines=True))
check("總長", cb.total_seconds(named) == 14.3)

# ----- 4 -----
folder = os.path.join("輸出")
taken = {os.path.join(folder, "訪談_開場.mp4")}
paths = cb.output_paths([{"start": 0, "end": 1, "name": "開場"}, {"start": 1, "end": 2, "name": "開場"},
                         {"start": 2, "end": 3, "name": 'Q&A: "問答"?'}, {"start": 3, "end": 4, "name": "..."},
                         {"start": 4, "end": 5, "name": ""}], folder, "訪談", taken.__contains__)
check("輸出檔名：已經有的加 _2、同一份清單裡同名的再加", paths[:2] == [os.path.join(folder, "訪談_開場_2.mp4"),
                                                          os.path.join(folder, "訪談_開場_3.mp4")], str(paths))
check("Windows 不收的字元換成 _（連在一起的併成一個）", paths[2] == os.path.join(folder, "訪談_Q&A_ _問答_.mp4"), paths[2])
check("名字整個不剩：用預設名", paths[3] == os.path.join(folder, "訪談_片段04.mp4"), paths[3])
check("沒取名：用預設名", paths[4] == os.path.join(folder, "訪談_片段05.mp4"))

# ----- 5 -----
tl = cb.clip_timeline("/m.mp4", {"start": 2.0, "end": 5.0, "name": ""}, {"brightness": 0.1})
check("時間軸：主片那一段、帶調整", tl == {"main": [{"path": "/m.mp4", "in": 2.0, "out": 5.0,
                                              "adjust": {"brightness": 0.1}}], "overlays": [], "music": []}, str(tl))
check("沒調整就不帶", "adjust" not in cb.clip_timeline("/m.mp4", {"start": 0, "end": 1})["main"][0])
cues = [{"start": 0.5, "end": 2.5, "text": "跨頭", "words": [{"start": 0.5, "end": 1}]},
        {"start": 3.0, "end": 4.0, "text": "裡面"}, {"start": 4.5, "end": 6.0, "text": "跨尾"},
        {"start": 7.0, "end": 8.0, "text": "外面"}, {"start": 3.0, "end": 3.5, "text": "  "},
        {"start": 1.0, "end": 2.02, "text": "只露一點點"}]
got = cb.clip_cues(cues, {"start": 2.0, "end": 5.0})
check("字幕：平移到 0 起、跨頭尾切掉外面、外面的不要、空白的不要、只露不到 0.05 秒的不要",
      [(c["text"], c["start"], c["end"]) for c in got] == [("跨頭", 0.0, 0.5), ("裡面", 1.0, 2.0), ("跨尾", 2.5, 3.0)],
      str(got))
check("字幕：逐字時間拿掉（不會對不上）、不改傳進來的", "words" not in got[0] and cues[0]["start"] == 0.5)

# ----- 6 -----
shifted = cb.shift([{"start": 1.0, "end": 2.0, "name": "前"}, {"start": 3.0, "end": 6.0, "name": "跨"},
                    {"start": 7.0, "end": 8.0, "name": "後"}], 4.0, 2.0, insertclip.shift_time)
check("插入：前面不動、跨過的變長、後面推", [(x["start"], x["end"]) for x in shifted] == [(1.0, 2.0), (3.0, 8.0), (9.0, 10.0)],
      str(shifted))

# ----- 7 -----
state = project.new_state()
state.update(media="/x/m.mp4", basket=[{"start": 1, "end": 3, "name": "開場"}])
norm = project.normalize_state(state)
check("專案：切片籃存得進去", norm.get("basket") == [{"start": 1.0, "end": 3.0, "name": "開場"}], str(norm.get("basket")))
check("專案：空的不寫（舊程式照舊打得開）", "basket" not in project.normalize_state(dict(state, basket=[])))
try:
    project.normalize_state(dict(state, basket=[{"start": 1, "end": 1.01}]))
    bad = ""
except project.ProjectError as exc:
    bad = str(exc)
check("專案：壞的講是第幾段", "第 1 段" in bad and "太短" in bad, bad)
inserted, _dropped = insertclip.shift_state(norm, 2.0, 5.0, "/x/m_插入1.mp4")
check("插入：切片籃跟著推", inserted["basket"] == [{"start": 1.0, "end": 8.0, "name": "開場"}], str(inserted.get("basket")))
import tempfile  # noqa: E402
proj_path = os.path.join(tempfile.mkdtemp(), "p.srtproj")
open(os.path.join(os.path.dirname(proj_path), "m.mp4"), "wb").close()
saved = project.save(dict(norm, media=os.path.join(os.path.dirname(proj_path), "m.mp4")), proj_path)
loaded, _missing = project.load(saved)
check("專案檔：存進檔案、讀得回來（含名字）", loaded.get("basket") == norm["basket"], str(loaded.get("basket")))
check("專案檔：空的不寫進檔案", '"basket"' not in json.dumps(project.to_document(dict(norm, basket=[]), proj_path)))
appended = insertclip.append_state(norm, [(10.0, 3.0)], "/x/m_接片1.mp4")
check("接片：切片籃不動", appended["basket"] == norm["basket"])

# ----- 8 -----
check("直式：存 True、橫式不寫", cb.normalize([{"start": 0, "end": 1, "vertical": True},
                                         {"start": 1, "end": 2, "vertical": False}])
      == [{"start": 0.0, "end": 1.0, "name": "", "vertical": True}, {"start": 1.0, "end": 2.0, "name": ""}])
check("直式：不是 true／false 拒收", "直式" in raises(lambda: cb.normalize([{"start": 0, "end": 1, "vertical": "yes"}])))
v = cb.set_vertical(three, 1, True)
check("set_vertical：打開、不改傳進來的", v[1].get("vertical") is True and "vertical" not in three[1])
check("set_vertical：關掉就拿掉", "vertical" not in cb.set_vertical(v, 1, False)[1])
check("set_vertical：超出範圍不動", cb.set_vertical(three, 7, True) == three)
check("直式的檔名加「_直式」（同一段的橫式分得開）", cb.output_paths(
    [{"start": 0, "end": 1, "name": "開場"}, {"start": 0, "end": 1, "name": "開場", "vertical": True}], "o", "片",
    lambda _p: False) == [os.path.join("o", "片_開場.mp4"), os.path.join("o", "片_開場_直式.mp4")])
check("清單標〔直式〕、放在名字前面（長名字截掉也看得到）", cb.label(v, 1, two_lines=True).startswith("02　〔直式〕b\n")
      and "〔直式〕" not in cb.label(v, 0), cb.label(v, 1, two_lines=True))
check("插入時直式跟著留著", cb.shift(v, 0.0, 1.0, insertclip.shift_time)[1].get("vertical") is True)
many, added, skipped = cb.add_many([{"start": 1.0, "end": 3.0, "name": "舊"}],
                                   [(1.0, 3.0, "重複"), (5, 4, "反了"), (6, 6.02, "太短"), (7, 9, None), (7, 9, "又重複")],
                                   duration=8.5)
check("一次加多段：重複的、太短的跳過，反了的對調，超過片長夾住",
      [(x["start"], x["end"], x["name"]) for x in many] == [(1.0, 3.0, "舊"), (4.0, 5.0, "反了"), (7.0, 8.5, "")]
      and (added, skipped) == (2, 3), f"{many} {added} {skipped}")
check("標記 → 段落：到下一個、最後一個到片尾、照時間排、名字用備註",
      cb.marker_ranges([{"t": 6.0, "note": ""}, {"t": 1.0, "note": "開場"}], 10.0) == [(1.0, 6.0, "開場"), (6.0, 10.0, "")])
check("標記 → 段落：太短的不要（兩個標記貼在一起、最後一個就在片尾）",
      cb.marker_ranges([{"t": 1.0}, {"t": 1.02}, {"t": 9.98}], 10.0) == [(1.02, 9.98, "")])
check("沒有標記：沒有段落", cb.marker_ranges([], 10.0) == [])

print()
print("FAIL:", len(failures)) if failures else print("全部通過")
sys.exit(1 if failures else 0)
