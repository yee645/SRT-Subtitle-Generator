# -*- coding: utf-8 -*-
"""
剪輯器 E-14b3：AI 照字幕推薦配樂與音效（subtitle/aisound.py）。介面在 test_qt_ai_sound.py。

1. 送出去的只有字幕文字（每句一行、編號），沒有時間；分批跟建議剪點一樣。
2. parse_reply：配樂的搜尋詞、音效的句子編號換成整份第幾句與時間（在本機換）；編號超出這一批、
   同一句第二個、沒有搜尋詞的不收；一批最多 MAX_SFX_PER_BATCH 個；搜尋詞整理過；原因截短。讀不懂拋錯。
3. merge：配樂用第一批有的，音效全部照時間排。
4. best_match／suggestions：只挑聲音；配樂偏好長的、音效偏好短的；對不上寫「沒有」；配樂在最前面放 0 秒。
5. placements：勾了而且有找到聲音的才放，照時間排。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import aisound  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, error=aisound.SoundReplyError):
    try:
        fn()
    except error:
        return True
    return False


cues = [{"start": i * 2.0 + 0.5, "end": i * 2.0 + 1.5, "text": t} for i, t in enumerate(
    ["大家好", "今天\n來開箱", "叮咚！門鈴響了", "哇 太扯了", "謝謝收看", "掰掰"])]

# ----- 1 -----
parts = aisound.batches(cues)
system, user = aisound.build_prompt(parts[0][1])
check("送出去的只有文字、每句一行編號", user.splitlines()[:3] == ["1. 大家好", "2. 今天 來開箱", "3. 叮咚！門鈴響了"], user)
check("沒有時間", "0.5" not in user and "2.5" not in user and "秒" not in user)
check("系統提示講要 JSON", "music" in system and "sfx" in system)
check("分批", [start for start, _t in aisound.batches(cues, 4)] == [0, 4])
check("寫明送什麼", "不送時間" in aisound.what_is_sent(6) and "6 句" in aisound.what_is_sent(6))

# ----- 2 -----
reply = "好的：```json\n" + json.dumps({
    "music": {"words": ["輕快", "Upbeat", "輕快", " 烏克麗麗 "], "why": "開箱影片" * 20},
    "sfx": [{"n": 3, "words": ["叮咚", "doorbell"], "why": "門鈴"}, {"n": 3, "words": ["鈴"]},
            {"n": 4, "words": ["驚訝", "wow"]}, {"n": 9, "words": ["超出"]}, {"n": 2, "words": []},
            {"n": "x", "words": ["x"]}, {"n": True, "words": ["布林"]}, "壞的", {"n": 1, "words": "不是清單"}]},
    ensure_ascii=False) + "\n```"
got = aisound.parse_reply(reply, 0, cues)
check("配樂的搜尋詞整理過", got["music"]["words"] == ["輕快", "upbeat", "烏克麗麗"], str(got["music"]))
check("原因截短", len(got["music"]["why"]) == aisound.MAX_WHY_CHARS)
check("音效換成整份第幾句與時間", [(s["index"], s["at"]) for s in got["sfx"]] == [(2, 4.5), (3, 6.5)], str(got["sfx"]))
check("同一句第二個、超出、沒搜尋詞、壞的不收", len(got["sfx"]) == 2 and got["sfx"][0]["words"] == ["叮咚", "doorbell"])
later = aisound.parse_reply(json.dumps({"sfx": [{"n": 1, "words": ["掌聲"]}]}), 4, cues, count=4)
check("第二批：編號從那一批算", later["sfx"][0]["index"] == 4 and later["sfx"][0]["at"] == 8.5 and later["music"] is None)
check("第二批超出那一批的不收", aisound.parse_reply(json.dumps({"sfx": [{"n": 3, "words": ["掌聲"]}]}), 4, cues,
                                                    count=4)["sfx"] == [])
many = json.dumps({"sfx": [{"n": n, "words": ["音"]} for n in range(1, 7)]})
check("一批最多 MAX_SFX_PER_BATCH 個", len(aisound.parse_reply(many, 0, cues * 3)["sfx"]) == 6
      and len(aisound.parse_reply(json.dumps({"sfx": [{"n": n, "words": ["音"]} for n in range(1, 13)]}), 0,
                                  cues * 3)["sfx"]) == aisound.MAX_SFX_PER_BATCH)
check("音效照時間排", [s["at"] for s in aisound.parse_reply(json.dumps(
    {"sfx": [{"n": 5, "words": ["a"]}, {"n": 2, "words": ["b"]}]}), 0, cues)["sfx"]] == [2.5, 8.5])
check("配樂沒搜尋詞＝沒有配樂", aisound.parse_reply(json.dumps({"music": {"words": []}, "sfx": []}), 0, cues)["music"] is None)
check("讀不懂拋錯", raises(lambda: aisound.parse_reply("沒有 JSON", 0, cues))
      and raises(lambda: aisound.parse_reply(json.dumps({"other": 1}), 0, cues))
      and raises(lambda: aisound.parse_reply(json.dumps({"music": "x", "sfx": "y"}), 0, cues)))
check("SoundReplyError 是 ValueError", issubclass(aisound.SoundReplyError, ValueError))

# ----- 3 -----
merged = aisound.merge([{"music": None, "sfx": [{"at": 9.0}]}, {"music": {"words": ["a"]}, "sfx": [{"at": 1.0}]},
                        {"music": {"words": ["b"]}, "sfx": []}])
check("merge：配樂用第一個有的、音效照時間排", merged["music"] == {"words": ["a"]}
      and [s["at"] for s in merged["sfx"]] == [1.0, 9.0])

# ----- 4 -----
items = [
    {"id": "1", "name": "門鈴叮咚", "kind": "audio", "category": "sfx", "tags": ["提示音"], "seconds": 2, "path": "/a/ding.wav"},
    {"id": "2", "name": "叮咚長版", "kind": "audio", "category": "music", "tags": [], "seconds": 120, "path": "/a/dl.mp3"},
    {"id": "3", "name": "輕快烏克麗麗", "kind": "audio", "category": "music", "tags": ["輕快"], "seconds": 95,
     "path": "/a/uke.mp3"},
    {"id": "4", "name": "輕快短版", "kind": "audio", "category": "sfx", "tags": ["輕快"], "seconds": 4, "path": "/a/s.mp3"},
    {"id": "5", "name": "叮咚畫面", "kind": "video", "category": "video", "tags": ["叮咚"], "seconds": 3, "path": "/a/v.mp4"},
]
check("音效偏好短的", aisound.best_match(items, ["叮咚"], "short")["id"] == "1")
check("配樂偏好長的", aisound.best_match(items, ["輕快"], "long")["id"] == "3")
check("只挑聲音", aisound.best_match([items[4]], ["叮咚"], "short") is None)
check("對不上是 None", aisound.best_match(items, ["掌聲"], "short") is None)
rows = aisound.suggestions({"music": {"words": ["輕快"], "why": "開箱"},
                            "sfx": [{"index": 2, "at": 4.5, "words": ["叮咚"], "why": "門鈴"},
                                    {"index": 3, "at": 6.5, "words": ["掌聲"], "why": ""}]}, items)
check("配樂在最前面、放 0 秒", rows[0]["kind"] == "music" and rows[0]["at"] == 0.0 and rows[0]["path"] == "/a/uke.mp3")
check("音效找到素材", rows[1]["path"] == "/a/ding.wav" and rows[1]["name"] == "門鈴叮咚")
check("對不上的路徑是空的", rows[2]["path"] == "" and rows[2]["name"] == "")
check("describe：配樂", aisound.describe(rows[0]) == "配樂・整支（從頭開始）：輕快 → 輕快烏克麗麗（開箱）", aisound.describe(rows[0]))
check("describe：音效", aisound.describe(rows[1]) == "音效・第 3 句（4.5 秒）：叮咚 → 門鈴叮咚（門鈴）", aisound.describe(rows[1]))
check("describe：對不上", "素材庫裡沒有對得上的" in aisound.describe(rows[2]))
check("沒有配樂建議就不列", aisound.suggestions({"music": None, "sfx": []}, items) == [])

# ----- 5 -----
check("placements：有找到的才放、照時間排", aisound.placements([rows[2], rows[1], rows[0]]) == [
    ("/a/uke.mp3", 0.0), ("/a/ding.wav", 4.5)])

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 照字幕推薦配樂與音效（E-14b3）規則測試全數通過。")
