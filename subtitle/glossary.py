# -*- coding: utf-8 -*-
"""
剪輯器 E-19c：翻譯術語表。

第三次群體試用評估（2026-12-13）：翻譯的系統提示寫死，公司名、產品名、專有名詞每一批翻得不一樣。
使用者在翻譯視窗填術語表，一行一組「原文=譯文」（全形＝也可以），翻譯時**只把這一批字幕裡真的出現的**
詞條附進系統提示——沒出現的詞不送出去（寧可漏、不多送），也不會讓提示無謂變長。

- `parse(text)`：術語表文字 → [(原文, 譯文)]；空行、# 開頭的註解、缺一邊的行略過；同一個原文只留第一組；
  每組最多 MAX_LEN 字、最多 MAX_ENTRIES 組。
- `from_config(config)`：讀設定 translate.glossary。
- `relevant(entries, texts)`：這一批字幕裡出現的詞條（英文不分大小寫）。
- `instruction(entries)`：附在系統提示後面的那段文字；沒有詞條回傳空字串（提示跟原本一模一樣）。
- `describe(entries, texts)`：給介面的一句話（幾組、這次會附上幾組）。

純文字處理、零 GUI 依賴、不 import config。
"""

MAX_ENTRIES = 200
MAX_LEN = 80
SEPARATORS = ("=", "＝")
EXAMPLE = "鴻海=Foxconn"


def _split(line):
    for sep in SEPARATORS:
        if sep in line:
            source, target = line.split(sep, 1)
            return source.strip(), target.strip()
    return None


def parse(text):
    """術語表文字 → [(原文, 譯文)]（照填的順序）。"""
    entries, seen = [], set()
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pair = _split(line)
        if not pair or not pair[0] or not pair[1]:
            continue
        source, target = pair[0][:MAX_LEN], pair[1][:MAX_LEN]
        if source.casefold() in seen:
            continue
        seen.add(source.casefold())
        entries.append((source, target))
        if len(entries) >= MAX_ENTRIES:
            break
    return entries


def from_config(config):
    """設定裡的術語表（translate.glossary）；沒有或壞掉回傳空清單。"""
    section = (config or {}).get("translate") if isinstance(config, dict) else None
    if not isinstance(section, dict):
        return []
    return parse(section.get("glossary") or "")


def relevant(entries, texts):
    """這幾句字幕裡真的出現的詞條（英文不分大小寫），照術語表的順序。"""
    joined = "\n".join(str(t or "") for t in texts or ()).casefold()
    return [(s, t) for s, t in entries or () if s.casefold() in joined]


def instruction(entries):
    """附在翻譯系統提示後面的固定譯法；沒有詞條回傳空字串。"""
    if not entries:
        return ""
    lines = "\n".join(f"- {source} => {target}" for source, target in entries)
    return ("Always translate these terms exactly as given (source => target), "
            "and keep them consistent across all lines:\n" + lines)


def describe(entries, texts):
    """介面上的一句話：術語表有幾組、這份字幕會用到（附上）幾組。"""
    if not entries:
        return f"沒有術語表：一行一組「原文=譯文」，例如 {EXAMPLE}。"
    used = relevant(entries, texts)
    return f"術語表 {len(entries)} 組；這份字幕用到 {len(used)} 組，翻譯時只附上用到的那幾組。"
