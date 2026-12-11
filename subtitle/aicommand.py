# -*- coding: utf-8 -*-
"""
AI 指令列（剪輯器 E-14d）：使用者打一句話（「字幕改成黃字黑邊」「每個剪點加溶接」「音樂調小一點」「第 3 到 5 句刪掉」），
AI **只能從下面 ACTIONS 這幾個程式現有的動作裡挑**、填參數，回一串步驟；程式逐條檢查、先列給使用者看，按了才做。
做不到的（不在清單裡、參數不合理）照實講，不猜。

送出去的（寧可漏翻、不可誤送）：只有使用者打的那句話、動作清單、**字幕有幾句**（「第幾句」要知道上限）。
**不送字幕文字、時間、檔名、影音**。功能代號是「剪輯建議」。

AI 回 JSON：{"steps": [{"action": 代號, "args": {...}}], "cannot": "做不到的部分（沒有就空字串）"}。
讀回來的每一步都照 ACTIONS 檢查、整理成固定格式；不認得的動作、參數不合理的那一步不收、原因寫進 problems。
零 GUI 依賴、不 import config。
"""
import re

from subtitle import assemble
from subtitle.aifind import json_object

FEATURE = "edit"
MAX_COMMAND_CHARS = 300
MAX_STEPS = 8
MAX_CANNOT_CHARS = 80
FONT_SIZES = (10, 120)
STROKE_WIDTHS = (0, 10)
MUSIC_PERCENT = (0, 200)     # 同 assemble 音樂 volume 上限 2
MAIN_PERCENT = (0, int(assemble.MAX_MAIN_VOLUME * 100))
CHANGE_PERCENT = (-90, 200)  # 相對調整：-90%～+200%
STYLE_KEYS = ("text_color", "stroke_color", "stroke_width", "font_size", "position_y")
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

# 動作代號 → (名稱, 給 AI 看的參數說明)。程式看得懂、做得到的只有這些。
ACTIONS = {
    "subtitle_style": ("改字幕樣式", '{"text_color": "#RRGGBB", "stroke_color": "#RRGGBB", "stroke_width": 0～10, '
                       '"font_size": 10～120, "position_y": 0.05～0.95（0 最上、1 最下）}，只填要改的'),
    "seams": ("每個剪點的接縫轉場", '{"type": "' + '"／"'.join(assemble.TRANSITIONS) + '"／""（硬切）}'),
    "music_volume": ("音樂音量（每一段音樂）", '{"percent": 0～200} 設成多少，或 {"change": -90～200} 照現在的增減百分之幾'),
    "main_volume": ("主片原聲音量", '{"percent": 0～%d} 或 {"change": -90～200}' % MAIN_PERCENT[1]),
    "delete_cues": ("刪掉字幕", '{"from": 第幾句, "to": 第幾句}（從 1 數起）'),
}
NAMES = {code: name for code, (name, _a) in ACTIONS.items()}
STYLE_NAMES = {"text_color": "字色", "stroke_color": "邊框色", "stroke_width": "邊框粗細", "font_size": "字級",
               "position_y": "高度"}


class CommandReplyError(ValueError):
    """AI 回的東西讀不懂。"""


def clean_command(text):
    """使用者打的那句：空白併起來、截到 MAX_COMMAND_CHARS 字。"""
    return " ".join(str(text or "").split())[:MAX_COMMAND_CHARS]


def build_prompt(command, cue_count):
    """(system, user)。user 只有那句話與字幕句數。"""
    lines = [f"- {code}：{name}，參數 {args}" for code, (name, args) in ACTIONS.items()]
    system = ("你是影片剪輯程式的指令助手。使用者用一句話說想做什麼，你只能從下面這些動作裡挑、填參數，"
              "照使用者說的順序排。清單裡沒有的、不確定的，不要硬湊，寫在 cannot 裡。顏色一律寫成 #RRGGBB。\n"
              + "\n".join(lines) +
              "\n只回一個 JSON 物件，不要其他文字："
              '{"steps": [{"action": "代號", "args": {...}}], "cannot": "做不到的部分，沒有就空字串"}')
    user = f"字幕共有 {int(cue_count)} 句。\n指令：{clean_command(command)}"
    return system, user


def what_is_sent(command):
    return f"你打的這句話（{len(clean_command(command))} 字）、程式能做的動作清單、字幕有幾句（不送字幕文字、時間、檔名，也不送影音檔）"


def _num(value, low, high, what):
    if isinstance(value, bool):
        raise ValueError(f"{what}不是數字")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what}不是數字") from None
    if not low <= number <= high:
        raise ValueError(f"{what}要在 {low:g}～{high:g} 之間")
    return number


def _volume(args, low, high):
    if "percent" in args:
        return {"percent": round(_num(args["percent"], low, high, "音量"))}
    if "change" in args:
        change = round(_num(args["change"], *CHANGE_PERCENT, "增減"))
        if change == 0:
            raise ValueError("增減是 0")
        return {"change": change}
    raise ValueError("沒有 percent 或 change")


def check_step(action, args, cue_count):
    """一步 → 整理過的 args；不合理拋 ValueError（訊息是原因）。"""
    if action not in ACTIONS:
        raise ValueError(f"程式沒有「{action}」這個動作")
    if not isinstance(args, dict):
        raise ValueError("參數格式不對")
    if action == "subtitle_style":
        out = {}
        for key in STYLE_KEYS:
            if key not in args:
                continue
            value = args[key]
            if key.endswith("_color"):
                if not isinstance(value, str) or not _HEX.match(value.strip()):
                    raise ValueError(f"{STYLE_NAMES[key]}不是 #RRGGBB")
                out[key] = value.strip().upper()
            elif key == "font_size":
                out[key] = int(round(_num(value, *FONT_SIZES, "字級")))
            elif key == "stroke_width":
                out[key] = int(round(_num(value, *STROKE_WIDTHS, "邊框粗細")))
            else:
                out[key] = round(_num(value, 0.05, 0.95, "高度"), 3)
        if not out:
            raise ValueError("沒有要改的樣式")
        return out
    if action == "seams":
        kind = args.get("type")
        if kind is None:
            kind = ""
        if kind != "" and kind not in assemble.TRANSITIONS:
            raise ValueError(f"沒有「{kind}」這種轉場")
        return {"type": kind}
    if action == "music_volume":
        return _volume(args, *MUSIC_PERCENT)
    if action == "main_volume":
        return _volume(args, *MAIN_PERCENT)
    # delete_cues
    if cue_count <= 0:
        raise ValueError("沒有字幕")
    try:
        a, b = int(args.get("from")), int(args.get("to", args.get("from")))
    except (TypeError, ValueError):
        raise ValueError("第幾句不是數字") from None
    if not 1 <= a <= b <= cue_count:
        raise ValueError(f"第 {a}～{b} 句超出範圍（共 {cue_count} 句）")
    return {"from": a, "to": b}


def parse_reply(text, cue_count):
    """
    回覆 → (steps, problems, cannot)。steps＝[{"action", "args"}]（照 AI 排的順序、最多 MAX_STEPS 步）；
    problems＝不收的那幾步的原因；cannot＝AI 自己說做不到的（截短）。讀不到 JSON 或沒有 steps 清單拋 CommandReplyError。
    """
    data = json_object(text, CommandReplyError("AI 的回覆裡找不到步驟"))
    raw = data.get("steps")
    if not isinstance(raw, list):
        raise CommandReplyError("AI 的回覆格式不對（沒有 steps 清單）")
    steps, problems = [], []
    for item in raw:
        if len(steps) >= MAX_STEPS:
            problems.append(f"一次最多 {MAX_STEPS} 步，後面的沒收")
            break
        if not isinstance(item, dict):
            problems.append("有一步格式不對")
            continue
        action = str(item.get("action", ""))
        try:
            args = check_step(action, item.get("args", {}), int(cue_count))
        except ValueError as exc:
            problems.append(f"{NAMES.get(action, action or '沒寫動作')}：{exc}")
            continue
        steps.append({"action": action, "args": args})
    cannot = data.get("cannot")
    cannot = " ".join(cannot.split())[:MAX_CANNOT_CHARS] if isinstance(cannot, str) else ""
    return steps, problems, cannot


def _vol_text(args):
    if "percent" in args:
        return f"設成 {args['percent']}%"
    change = args["change"]
    return f"調大 {change}%" if change > 0 else f"調小 {-change}%"


def describe(step):
    """清單上一步的寫法（使用者看得懂的話）。"""
    action, args = step["action"], step["args"]
    if action == "subtitle_style":
        parts = []
        for key in STYLE_KEYS:
            if key in args:
                value = args[key]
                if key == "position_y":
                    value = f"{value * 100:.0f}%"
                elif key == "font_size":
                    value = f"{value} 點"
                elif key == "stroke_width":
                    value = f"{value} 像素"
                parts.append(f"{STYLE_NAMES[key]} {value}")
        return "字幕樣式：" + "、".join(parts)
    if action == "seams":
        kind = args["type"]
        return f"每個剪點的接縫改成{assemble.TRANSITIONS[kind][0] if kind else '硬切'}"
    if action == "music_volume":
        return f"每一段音樂的音量{_vol_text(args)}"
    if action == "main_volume":
        return f"主片原聲音量{_vol_text(args)}"
    a, b = args["from"], args["to"]
    return f"刪掉第 {a} 句字幕" if a == b else f"刪掉第 {a}～{b} 句字幕（{b - a + 1} 句）"


def new_volume(current, args, high):
    """照 args（percent 或 change）算新的音量（倍數，1＝100%），夾在 0～high。"""
    if "percent" in args:
        value = args["percent"] / 100.0
    else:
        value = float(current) * (1 + args["change"] / 100.0)
    return round(min(max(value, 0.0), high), 2)


def merged_style(style, args):
    """樣式改完的樣子（不動原本的 dict）。"""
    return dict(style or {}, **args)


def without_cues(cues, first, last):
    """拿掉第 first～last 句（從 1 數起）之後的字幕清單（不動原本的）。"""
    return [dict(c) for n, c in enumerate(cues, 1) if not first <= n <= last]
