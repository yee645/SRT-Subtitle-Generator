# -*- coding: utf-8 -*-
"""
剪輯器 E-14d1：AI 指令列的核心（subtitle/aicommand.py）。

1. 送出去的：只有那句話（空白併起來、截斷）、動作清單、字幕有幾句；不送字幕文字。
2. 讀回覆：每一步照 ACTIONS 檢查——不認得的動作、顏色不是 #RRGGBB、數字超出範圍、句子超出範圍、轉場不認得都不收，
   原因寫進 problems；照 AI 排的順序；最多 MAX_STEPS 步；cannot 截短；讀不到 JSON 拋錯。
3. describe：每一步的寫法。
4. 算新值：音量（設成多少／照現在增減、夾在上限）、樣式合併、刪字幕。
5. 功能代號是「剪輯建議」。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import aiassist, aicommand  # noqa: E402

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


# ----- 1 -----
system, user = aicommand.build_prompt("  字幕改成\n黃字   黑邊 ", 42)
check("送那句話（空白併起來）與句數", user == "字幕共有 42 句。\n指令：字幕改成 黃字 黑邊", user)
check("系統提示列出每個動作、要 JSON", all(code in system for code in aicommand.ACTIONS) and "JSON" in system
      and "cannot" in system and "dissolve" in system)
check("那句話截斷", len(aicommand.clean_command("字" * 999)) == aicommand.MAX_COMMAND_CHARS)
check("說明送什麼", "不送字幕文字" in aicommand.what_is_sent("音樂小聲") and "4 字" in aicommand.what_is_sent("音樂小聲"))

# ----- 2 -----
reply = """好的
{"steps": [
  {"action": "subtitle_style", "args": {"text_color": "#ffd700", "stroke_color": "#000000", "stroke_width": 3.4, "nope": 1}},
  {"action": "seams", "args": {"type": "dissolve"}},
  {"action": "music_volume", "args": {"change": -30}},
  {"action": "delete_cues", "args": {"from": 3, "to": 5}},
  {"action": "rm_rf", "args": {}},
  {"action": "subtitle_style", "args": {"text_color": "黃色"}},
  {"action": "subtitle_style", "args": {"font_size": 500}},
  {"action": "seams", "args": {"type": "explode"}},
  {"action": "delete_cues", "args": {"from": 40, "to": 50}},
  {"action": "delete_cues", "args": {"from": 5, "to": 3}},
  {"action": "main_volume", "args": {"percent": 900}},
  {"action": "music_volume", "args": {}},
  {"action": "music_volume", "args": {"change": 0}},
  {"action": "main_volume", "args": {"percent": true}},
  {"action": "subtitle_style", "args": {}},
  "壞的"
], "cannot": "%s"}""" % ("加特效" * 50)
steps, problems, cannot = aicommand.parse_reply(reply, 42)
check("收四步、照 AI 的順序", [s["action"] for s in steps] == ["subtitle_style", "seams", "music_volume", "delete_cues"],
      str(steps))
check("樣式整理過（大寫、取整、不認得的鍵丟掉）", steps[0]["args"] == {"text_color": "#FFD700", "stroke_color": "#000000",
                                                     "stroke_width": 3}, str(steps[0]))
check("不收的都寫原因", len(problems) == 12 and "沒有「rm_rf」" in problems[0] and "#RRGGBB" in problems[1]
      and "10～120" in problems[2] and "explode" in problems[3] and "超出範圍" in problems[4] and "超出範圍" in problems[5]
      and "0～200" in problems[6] and "沒有 percent" in problems[7] and "是 0" in problems[8] and "不是數字" in problems[9]
      and "沒有要改" in problems[10] and "格式不對" in problems[11], "\n".join(problems))
check("cannot 截短", cannot == ("加特效" * 50)[:aicommand.MAX_CANNOT_CHARS])
many = '{"steps": [%s]}' % ",".join(['{"action": "seams", "args": {"type": ""}}'] * 12)
s2, p2, c2 = aicommand.parse_reply(many, 0)
check("最多 MAX_STEPS 步、講一聲", len(s2) == aicommand.MAX_STEPS and "最多" in p2[-1] and c2 == "")
check("硬切是空字串、沒給 type 也是硬切", s2[0]["args"] == {"type": ""}
      and aicommand.parse_reply('{"steps": [{"action": "seams", "args": {}}]}', 0)[0][0]["args"] == {"type": ""})
check("沒字幕不能刪", "沒有字幕" in aicommand.parse_reply('{"steps": [{"action": "delete_cues", "args": {"from": 1}}]}', 0)[1][0])
check("只給 from：刪那一句", aicommand.parse_reply('{"steps": [{"action": "delete_cues", "args": {"from": 2}}]}', 5)[0][0]["args"]
      == {"from": 2, "to": 2})
check("讀不到 JSON 拋錯", isinstance(error_of(aicommand.parse_reply, "沒有", 3), aicommand.CommandReplyError))
check("沒有 steps 拋錯", isinstance(error_of(aicommand.parse_reply, '{"cannot": "x"}', 3), aicommand.CommandReplyError))
check("空步驟加原因", aicommand.parse_reply('{"steps": [], "cannot": "不會做特效"}', 3) == ([], [], "不會做特效"))
check("高度範圍", "0.05～0.95" in aicommand.parse_reply(
    '{"steps": [{"action": "subtitle_style", "args": {"position_y": 1.5}}]}', 3)[1][0])

# ----- 3 -----
check("describe 樣式", aicommand.describe(steps[0]) == "字幕樣式：字色 #FFD700、邊框色 #000000、邊框粗細 3 像素",
      aicommand.describe(steps[0]))
check("describe 字級與高度", aicommand.describe({"action": "subtitle_style", "args": {"font_size": 40, "position_y": 0.5}})
      == "字幕樣式：字級 40 點、高度 50%")
check("describe 接縫", aicommand.describe(steps[1]) == "每個剪點的接縫改成溶接"
      and aicommand.describe({"action": "seams", "args": {"type": ""}}) == "每個剪點的接縫改成硬切")
check("describe 音量", aicommand.describe(steps[2]) == "每一段音樂的音量調小 30%"
      and aicommand.describe({"action": "main_volume", "args": {"percent": 150}}) == "主片原聲音量設成 150%"
      and aicommand.describe({"action": "main_volume", "args": {"change": 20}}) == "主片原聲音量調大 20%")
check("describe 刪字幕", aicommand.describe(steps[3]) == "刪掉第 3～5 句字幕（3 句）"
      and aicommand.describe({"action": "delete_cues", "args": {"from": 2, "to": 2}}) == "刪掉第 2 句字幕")

# ----- 4 -----
check("音量照現在調小", aicommand.new_volume(0.35, {"change": -30}, 2) == 0.24)
check("音量設成多少", aicommand.new_volume(0.35, {"percent": 80}, 2) == 0.8)
check("音量夾在上限", aicommand.new_volume(1.5, {"change": 200}, 2) == 2.0)
style = {"text_color": "#FFFFFF", "font_size": 26}
check("樣式合併、不動原本", aicommand.merged_style(style, {"text_color": "#FFD700"}) == {"text_color": "#FFD700", "font_size": 26}
      and style["text_color"] == "#FFFFFF")
cues = [{"start": i, "end": i + 0.5, "text": str(i)} for i in range(6)]
left = aicommand.without_cues(cues, 3, 5)
check("刪第 3～5 句", [c["text"] for c in left] == ["0", "1", "5"] and len(cues) == 6)

# ----- 5 -----
check("功能代號是剪輯建議", aicommand.FEATURE == "edit" and "edit" in aiassist.FEATURE_NAMES)

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("AI 指令列核心（E-14d1）測試全數通過。")
