# -*- coding: utf-8 -*-
"""
拖曳字幕塊的邊改時間（3.0 第 4 項第二階段）：規則全部在這裡，零 GUI 依賴。

時間軸只負責把滑鼠位置換成秒數、把結果畫出來；「可以拖到哪裡」由這裡決定，
日後任何介面（或鍵盤微調）共用同一套規則：

* 以毫秒為單位計算（SRT 的精度），回傳的秒數都是整毫秒。
* 一句至少 `MIN_DURATION` 秒——左邊不能拖過右邊，反之亦然。
* 不能拖進相鄰那句：左邊最多拖到上一句的結束、右邊最多拖到下一句的開始。
  原本就重疊的字幕不會被硬拉開，但也不能再拖得更重疊（界線取「原本的位置」
  與「鄰句邊界」較寬的那個）。
* 不能拖到 0 秒以前；知道片長時，右邊不能拖過片尾（原本就超過的同理保留）。
* 吸附：離吸附點（播放頭、鄰句的邊）夠近就貼上去——吸附後的值一樣要過上面
  的界線。

第四階段加上整句移動（`move_cue`）：長度不變，前後移動；界線與吸附規則同上
（開始或結束任一邊靠近吸附點都算），鍵盤微調也走這裡。

第三階段加上復原／重做與存檔：

* `EditHistory`：每一筆是「第幾句、改之前的 (開始, 結束)、改之後的」，復原
  就套回改之前的；做了新的修改，重做的那一疊就清掉（一般編輯器的慣例）。
* `changed_count`：跟「上次存檔（或載入）時」比，有幾句的時間不一樣——復原
  回存檔時的樣子就等於沒改，不會因為按過幾下就一直顯示「尚未存檔」。
* `save_cues`：存回 .srt／.vtt。先寫暫存檔再換名（寫到一半當掉不會留下半個
  檔案）；第一次覆蓋前把原檔複製成 `原檔名.bak`——載入時會拿掉斜體等標記、
  非 UTF-8 的檔案會改存成 UTF-8，留一份原檔才救得回來。`.bak` 已經存在就不
  再覆蓋，保住的永遠是最早的原檔。

3.0 第 11 項第一階段加上逐句改文字（`with_text`）：

* 換行統一成 `\n`，每一行去掉頭尾空白、拿掉空行；中間的換行保留（雙行字幕）。
* 改完是空的不收（拋 ValueError）：空字幕存成 SRT 會讓下次讀檔對不上；要整句拿掉是「刪除」。
* 復原／重做跟改時間同一疊（`EditHistory.record_text`），照做的順序一步一步退。
* `text_changed_count`：跟存檔時比，有幾句的文字不一樣（句數不同的部分由 `changed_count` 算）。

第 11 項第二階段加上新增、刪除、尋找取代：

* `place_new_cue`：新的一句放在播放頭那裡（落在某句裡面就接在那句後面），長 `NEW_CUE_LENGTH` 秒，
  不蓋到下一句、不超過片尾；放不下（剩不到 `MIN_DURATION`）就拋 ValueError，不硬塞。
* `with_cue_inserted`／`without_cue`：插入、拿掉一句，回傳新清單。
* `replace_text`：用 subtitle/textedit 的字面取代（可選只改哪幾句），取代完再整理一次；
  取代後會變成空的那幾句不改（回報出來，要拿掉請用刪除）——寧可漏改、不留空字幕。
* 復原：插入／刪除是一筆（"cue"：之前或之後是 None＝那句不在），全部取代整批是一筆（"cues"），
  跟改時間、改文字同一疊。
* `diff_counts`：跟存檔時比，先把沒變的句子對齊再數，所以插一句不會讓後面每一句都算成「改過」。

剪輯器版面 E-2b 加上分割（剪映、Premiere 的 Ctrl+B）：

* `cue_at`：播放頭底下是哪一句（重疊時開始得最晚的那句）。
* `split_cue`：在播放頭把一句切成兩句，兩段都至少 `MIN_DURATION`；字照時間比例分（`split_text`），
  附近有換行切在換行、其次標點或空白之後，都沒有就切在字中間——寧可切得不漂亮，也不讓一段變空。
* 復原：一筆（"split"），復原合回原本那一句（原文原時間），重做再切開。
"""

import copy
import difflib
import os
import shutil
import tempfile

from . import exporter

MIN_DURATION = 0.1
NEW_CUE_LENGTH = 2.0
HISTORY_LIMIT = 500
BACKUP_SUFFIX = ".bak"

START = "start"
END = "end"
BODY = "body"


def _ms(seconds):
    return int(round(float(seconds) * 1000))


def neighbours(cues, index):
    """
    第 index 句的鄰居邊界：(上一句的結束, 下一句的開始)，沒有就是 None。
    「上一句／下一句」依開始時間排序決定（清單本身不一定排好序）；零長度或
    時間倒過來的句子不算（時間軸也不畫它們）。
    """
    me = cues[index]
    my_start = _ms(me["start"])
    prev_end = next_start = None
    for i, cue in enumerate(cues):
        if i == index:
            continue
        start, end = _ms(cue["start"]), _ms(cue["end"])
        if end <= start:
            continue
        # 同一個開始時間的，清單裡排前面的算「上一句」（與 CueIndex 的穩定排序一致）
        before = start < my_start or (start == my_start and i < index)
        if before:
            prev_end = end if prev_end is None else max(prev_end, end)
        else:
            next_start = start if next_start is None else min(next_start, start)
    return (None if prev_end is None else prev_end / 1000.0,
            None if next_start is None else next_start / 1000.0)


def snap(seconds, targets, tolerance):
    """離 seconds 最近、而且在 tolerance 秒以內的吸附點；沒有就原值。"""
    best = None
    for target in targets or ():
        if target is None:
            continue
        gap = abs(float(target) - float(seconds))
        if gap <= tolerance and (best is None or gap < best[0]):
            best = (gap, float(target))
    return seconds if best is None else best[1]


def drag_edge(cues, index, edge, seconds, duration=None, snap_to=(), snap_tolerance=0.0,
              min_duration=MIN_DURATION):
    """
    把第 index 句的 edge（"start"／"end"）拖到 seconds，回傳合法的 (開始, 結束) 秒數。
    snap_to：額外的吸附點（例如播放頭）；鄰句的邊一律是吸附點。
    """
    if edge not in (START, END):
        raise ValueError(f"edge 只能是 {START!r} 或 {END!r}：{edge!r}")
    cue = cues[index]
    start, end = _ms(cue["start"]), _ms(cue["end"])
    min_ms = _ms(min_duration)
    prev_end, next_start = neighbours(cues, index)
    targets = list(snap_to or ()) + [prev_end, next_start]
    t = _ms(snap(seconds, targets, snap_tolerance))
    if edge == START:
        low = 0
        if prev_end is not None:
            low = max(low, min(_ms(prev_end), start))
        high = max(end - min_ms, low)
        start = min(max(t, low), high)
    else:
        high = None
        if next_start is not None:
            high = max(_ms(next_start), end)
        if duration:
            limit = max(_ms(duration), end)
            high = limit if high is None else min(high, limit)
        low = start + min_ms
        end = max(t, low) if high is None else min(max(t, low), max(high, low))
    return start / 1000.0, end / 1000.0


def move_cue(cues, index, seconds, duration=None, snap_to=(), snap_tolerance=0.0):
    """
    把第 index 句整句移到 seconds 開始（長度不變），回傳合法的 (開始, 結束) 秒數。
    不能移進鄰句（原本就重疊的不會更重疊）、不出片頭、不過片尾；開始或結束離吸
    附點（snap_to 與鄰句的邊）夠近就貼上去，取最近的那個。
    """
    cue = cues[index]
    start, end = _ms(cue["start"]), _ms(cue["end"])
    length = end - start
    prev_end, next_start = neighbours(cues, index)
    t = _ms(seconds)
    tolerance = _ms(snap_tolerance)
    if tolerance > 0:
        best = None
        for target in list(snap_to or ()) + [prev_end, next_start]:
            if target is None:
                continue
            target = _ms(target)
            for offset in (0, length):  # 開始貼上去，或結束貼上去
                gap = abs(target - (t + offset))
                if gap <= tolerance and (best is None or gap < best[0]):
                    best = (gap, target - offset)
        if best is not None:
            t = best[1]
    low = 0
    if prev_end is not None:
        low = max(low, min(_ms(prev_end), start))
    high = None
    if next_start is not None:
        high = max(_ms(next_start), end) - length
    if duration:
        limit = max(_ms(duration), end) - length
        high = limit if high is None else min(high, limit)
    t = max(t, low)
    if high is not None:
        t = min(t, high)  # high ≥ 原本的開始 ≥ low：原地不動一定合法，不會夾出空區間
    return t / 1000.0, (t + length) / 1000.0


def edge_at(start, end, seconds, tolerance):
    """
    seconds 落在這一句的哪裡："start"／"end"（邊的 tolerance 秒以內）、"body"、
    或 None（不在這句上）。方塊太窄時兩個邊的範圍各佔一半，不會永遠只抓得到一邊。
    """
    start, end, seconds = float(start), float(end), float(seconds)
    if not start - tolerance <= seconds <= end + tolerance:
        return None
    reach = min(tolerance, (end - start) / 2)
    if seconds <= start + reach:
        return START
    if seconds >= end - reach:
        return END
    return BODY



def with_times(cues, index, start, end):
    """
    回傳改過第 index 句時間的新清單（其餘句子與欄位原封不動，不改到傳進來的清單）。

    整句移動（開始與結束移動一樣多）時，逐字時間軸（cue["words"]）跟著平移——
    不然 karaoke／word 動態字幕的字會跟聲音錯開。只拖一邊時逐字時間不動：燒錄與
    預覽本來就把字的時間夾在句子範圍內。
    """
    out = [dict(c) for c in cues]
    cue = out[index]
    shift_ms = _ms(start) - _ms(cue["start"])
    if cue.get("words") and shift_ms and _ms(end) - _ms(cue["end"]) == shift_ms:
        shift = shift_ms / 1000.0
        cue["words"] = [dict(w, start=round(float(w["start"]) + shift, 3),
                             end=round(float(w["end"]) + shift, 3))
                        if "start" in w and "end" in w else dict(w)
                        for w in cue["words"]]
    cue["start"] = float(start)
    cue["end"] = float(end)
    return out


def clean_text(text):
    """使用者打的字整理成字幕文字：換行統一、每行去頭尾空白、拿掉空行。"""
    lines = str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.strip() for line in lines if line.strip())


def with_text(cues, index, text):
    """回傳第 index 句換成新文字的新清單（不動原本的）；整理後是空的就拋 ValueError。"""
    if not 0 <= index < len(cues):
        raise IndexError(index)
    cleaned = clean_text(text)
    if not cleaned:
        raise ValueError("字幕的文字不能是空的")
    out = [dict(c) for c in cues]
    out[index]["text"] = cleaned
    return out


def text_changed_count(cues, saved):
    """cues 與存檔時的 saved 相比，文字不一樣的句數（依清單位置比；多出來的句子由 changed_count 算）。"""
    return sum(1 for now, then in zip(cues, saved) if now.get("text", "") != then.get("text", ""))


def place_new_cue(cues, seconds, duration=None, length=NEW_CUE_LENGTH):
    """
    新增的一句放哪裡：回傳 (插在第幾個, 開始, 結束)。從 seconds（播放頭）開始；落在某句裡面就
    往後接到那句結束（一路接到沒有字幕的地方）；最長 length 秒，不蓋到下一句、不超過片長。
    剩下的空位不到 MIN_DURATION 就拋 ValueError。清單要照開始時間排好（載入時就是）。
    """
    spans = [(_ms(c["start"]), _ms(c["end"])) for c in cues]
    start = max(0, _ms(seconds))
    moved = True
    while moved:
        moved = False
        for begin, end in spans:
            if begin <= start < end:
                start = end
                moved = True
    limit = start + _ms(length)
    later = [begin for begin, _end in spans if begin > start]
    if later:
        limit = min(limit, min(later))
    if duration is not None and duration > 0:
        limit = min(limit, _ms(duration))
    if limit - start < _ms(MIN_DURATION):
        raise ValueError("播放頭這裡沒有空位放新的一句（跟下一句或片尾太近）")
    position = sum(1 for begin, _end in spans if begin <= start)
    return position, start / 1000.0, limit / 1000.0


def with_cue_inserted(cues, index, cue):
    """回傳在第 index 個位置插入 cue 的新清單（文字整理過；空的拋 ValueError）。"""
    if not 0 <= index <= len(cues):
        raise IndexError(index)
    text = clean_text(cue.get("text", ""))
    if not text:
        raise ValueError("字幕的文字不能是空的")
    out = [dict(c) for c in cues]
    out.insert(index, dict(cue, start=float(cue["start"]), end=float(cue["end"]), text=text))
    return out


def without_cue(cues, index):
    """回傳拿掉第 index 句的新清單。"""
    if not 0 <= index < len(cues):
        raise IndexError(index)
    out = [dict(c) for c in cues]
    del out[index]
    return out


SPLIT_BREAKS = "，。、！？；：…,.!?;:"


def cue_at(cues, seconds):
    """播放頭落在哪一句裡（開始 ≤ t < 結束）；重疊時取開始得最晚的那句（跟時間軸、CueIndex 一致）。沒有回傳 -1。"""
    t = _ms(seconds)
    best, best_start = -1, None
    for i, cue in enumerate(cues):
        start, end = _ms(cue["start"]), _ms(cue["end"])
        if start <= t < end and (best_start is None or start >= best_start):
            best, best_start = i, start
    return best


def split_text(text, ratio):
    """
    分割一句時字怎麼分：照時間的比例找切點，附近（字數的四分之一以內）有換行就切在換行、其次標點或空白之後；
    都沒有就照比例切在字的中間。回傳 (前半, 後半)，兩段都整理過；有一段會是空的（例如只有一個字）拋 ValueError。
    """
    text = clean_text(text)
    if len(text) < 2:
        raise ValueError("這句只有一個字，不能分割")
    target = min(max(int(round(len(text) * ratio)), 1), len(text) - 1)
    reach = max(2, len(text) // 4)

    def nearest(positions):
        near = [k for k in positions if 1 <= k <= len(text) - 1 and abs(k - target) <= reach]
        return min(near, key=lambda k: (abs(k - target), k)) if near else None

    cut = nearest([i for i, ch in enumerate(text) if ch == "\n"])  # 雙行字幕：切在換行那裡
    if cut is None:
        cut = nearest([i + 1 for i, ch in enumerate(text) if ch in SPLIT_BREAKS or ch.isspace()])
    if cut is None:
        cut = target
    left, right = clean_text(text[:cut]), clean_text(text[cut:])
    if not left or not right:
        raise ValueError("分割後有一段沒有字，不能分割")
    return left, right


def split_cue(cues, index, seconds):
    """
    在 seconds 把第 index 句切成兩句（剪映、Premiere 的「分割」）：前一句到 seconds 結束、後一句從 seconds 開始，
    字照 split_text 分。兩段都要至少 MIN_DURATION 秒，不然拋 ValueError。回傳新清單（多一句）。
    """
    if not 0 <= index < len(cues):
        raise IndexError(index)
    cue = cues[index]
    start, end, t = _ms(cue["start"]), _ms(cue["end"]), _ms(seconds)
    if t - start < _ms(MIN_DURATION) or end - t < _ms(MIN_DURATION):
        raise ValueError("播放頭離這句的開頭或結尾太近，切了會有一段太短")
    left, right = split_text(cue.get("text", ""), (t - start) / (end - start))
    out = [dict(c) for c in cues]
    out[index:index + 1] = [dict(cue, end=t / 1000.0, text=left), dict(cue, start=t / 1000.0, text=right)]
    return out


def replace_text(cues, term, replacement, case_sensitive=False, only=None):
    """
    字面尋找取代（不改傳進來的清單）。回傳 (新清單, 取代了幾處, 改到的句子, 因為會變空而沒改的句子)。
    only＝只在這幾句裡取代（None＝全部）。取代完每句再用 clean_text 整理（拿掉多出來的頭尾空白）。
    """
    from .textedit import replace_in_cues
    replaced, _total = replace_in_cues(cues, term, replacement, case_sensitive, only_indices=only)
    out = [dict(c) for c in cues]
    count = 0
    changed, emptied = [], []
    for index, (old, new) in enumerate(zip(cues, replaced)):
        if new is old or new.get("text") == old.get("text"):
            continue
        text = clean_text(new.get("text", ""))
        if not text:
            emptied.append(index)
            continue
        hits = len(_pattern(term, case_sensitive).findall(old.get("text") or ""))
        out[index] = dict(new, text=text)
        if out[index] != old:
            changed.append(index)
            count += hits
    return out, count, changed, emptied


def _pattern(term, case_sensitive):
    import re
    return re.compile(re.escape(term), 0 if case_sensitive else re.IGNORECASE)


def diff_counts(cues, saved):
    """
    cues 跟存檔時的 saved 比：回傳 {"times", "texts", "added", "removed"}。先把完全沒變的句子對齊，
    剩下一段一段照位置配對：配得上的比時間與文字，多出來的算新增、少掉的算刪除。
    """
    def key(c):
        return (_ms(c["start"]), _ms(c["end"]), c.get("text", ""))
    now_keys, then_keys = [key(c) for c in cues], [key(c) for c in saved]
    counts = {"times": 0, "texts": 0, "added": 0, "removed": 0}
    matcher = difflib.SequenceMatcher(None, then_keys, now_keys, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            continue
        pairs = min(a1 - a0, b1 - b0)
        for then, now in zip(then_keys[a0:a0 + pairs], now_keys[b0:b0 + pairs]):
            counts["times"] += then[:2] != now[:2]
            counts["texts"] += then[2] != now[2]
        counts["added"] += (b1 - b0) - pairs
        counts["removed"] += (a1 - a0) - pairs
    return counts


def changed_count(cues, saved):
    """cues 與存檔時的 saved 相比，時間不一樣的句數（依清單位置比；長度不同時多出來的都算）。"""
    count = abs(len(cues) - len(saved))
    for now, then in zip(cues, saved):
        if (_ms(now["start"]), _ms(now["end"])) != (_ms(then["start"]), _ms(then["end"])):
            count += 1
    return count


class EditHistory:
    """改時間、改文字、新增刪除、取代的復原／重做紀錄（只記改到的那幾句，不存整份清單的複本）。"""

    def __init__(self, limit=HISTORY_LIMIT):
        self.limit = limit
        self._done = []
        self._undone = []
        self._merge = None  # 最上面那一筆是哪一串連續調整（E-8b）；None＝不跟下一筆合併

    def clear(self):
        self._done.clear()
        self._undone.clear()
        self._merge = None

    def end_merge(self):
        """一串連續調整結束（例如數字框按 Enter 或離開）：下一筆另記，不再併進最上面那一筆。"""
        self._merge = None

    def record(self, index, before, after, merge=None):
        """
        記一筆：第 index 句從 before=(開始, 結束) 改成 after。merge 給一個鍵（例如 ("start", 3)）時，
        跟最上面那一筆同一個鍵就併成一筆（從最早的 before 改到這次的 after；改回原樣就整筆拿掉）。
        """
        before = (float(before[0]), float(before[1]))
        after = (float(after[0]), float(after[1]))
        if before == after:
            return
        self._push(("times", index, before, after), merge)

    def record_text(self, index, before, after):
        """記一筆：第 index 句的文字從 before 改成 after。"""
        if before == after:
            return
        self._push(("text", index, str(before), str(after)))

    def record_insert(self, index, cue):
        """記一筆：在第 index 個位置加了 cue。"""
        self._push(("cue", index, None, dict(cue)))

    def record_delete(self, index, cue):
        """記一筆：拿掉了第 index 句（cue 是拿掉前的樣子）。"""
        self._push(("cue", index, dict(cue), None))

    def record_split(self, index, before, after):
        """記一筆：第 index 句（before）分割成 after 的兩句。復原合回一句、重做再切開。"""
        self._push(("split", index, (dict(before),), tuple(dict(c) for c in after)))

    def record_block(self, index, removed, inserted=()):
        """
        記一筆（E-14d2）：從第 index 句起拿掉 removed 那幾句、放進 inserted（例如一次刪掉好幾句）。整批一步復原：
        復原放回 removed、重做再拿掉。
        """
        removed = tuple(dict(c) for c in removed)
        inserted = tuple(dict(c) for c in inserted)
        if not removed and not inserted:
            return
        self._push(("block", index, (len(inserted), removed), (len(removed), inserted)))

    def record_cues(self, indices, before, after):
        """記一筆整批的（全部取代）：indices 這幾句從 before 換成 after（都是整句的 dict）。"""
        if not indices:
            return
        self._push(("cues", tuple(indices), tuple(dict(c) for c in before), tuple(dict(c) for c in after)))

    def record_tracks(self, before, after, merge=None):
        """
        記一筆素材軌（疊加、音樂）的修改：before／after 是整份素材軌（{"overlays": [...], "music": [...]}）。
        跟字幕的修改排在同一條復原順序裡（Ctrl+Z 退最後做的那一件）；字幕清單不受影響。merge 同 record()。
        """
        before, after = _copy_tracks(before), _copy_tracks(after)
        if before == after:
            return
        self._push(("tracks", None, before, after), merge)

    def record_cuts(self, before, after):
        """
        記一筆手動剪點的修改（E-10a）：before／after 是整份手動剪點 [(開始, 結束), …]，
        或 {"manual": 手動剪點, "splits": 主片切點}（E-10b；step_cuts 就回傳同樣格式的 dict）。
        跟字幕、素材軌排在同一條復原順序裡；用 step_cuts() 退回去。
        """
        before, after = _copy_cuts(before), _copy_cuts(after)
        if before == after:
            return
        self._push(("cuts", None, before, after))

    def step_cuts(self, redo=False):
        """復原（或重做）一筆手動剪點的修改，回傳那時候的整份手動剪點（複本）；下一步不是剪點拋 ValueError。"""
        if self.next_kind(redo) != "cuts":
            raise ValueError("下一步不是剪點的修改")
        self._merge = None
        source, target = (self._undone, self._done) if redo else (self._done, self._undone)
        entry = source.pop()
        target.append(entry)
        value = entry[3] if redo else entry[2]
        if isinstance(value, dict):
            out = {"manual": list(value["manual"]), "splits": list(value["splits"])}
            if value.get("order"):  # E-10e：有排序才帶（沒有＝照時間排）
                out["order"] = list(value["order"])
            return out
        return list(value)

    def next_kind(self, redo=False):
        """下一步復原（redo=True：重做）的是哪一種（"times"／"text"／"cue"／"split"／"cues"／"block"／"tracks"／"cuts"）；沒有是 None。"""
        stack = self._undone if redo else self._done
        return stack[-1][0] if stack else None

    def step_tracks(self, redo=False):
        """復原（或重做）一筆素材軌的修改，回傳那時候的整份素材軌（複本）；下一步不是素材軌拋 ValueError。"""
        if self.next_kind(redo) != "tracks":
            raise ValueError("下一步不是素材軌的修改")
        self._merge = None
        source, target = (self._undone, self._done) if redo else (self._done, self._undone)
        entry = source.pop()
        target.append(entry)
        return _copy_tracks(entry[3] if redo else entry[2])

    def forget(self, kind):
        """拿掉某一種的全部紀錄（換片子時素材軌清空，舊的素材軌紀錄不能再套回來）。字幕的紀錄各自獨立，不受影響。"""
        self._done[:] = [e for e in self._done if e[0] != kind]
        self._undone[:] = [e for e in self._undone if e[0] != kind]
        self._merge = None

    def _push(self, entry, merge=None):
        top = self._done[-1] if self._done else None
        if merge is not None and merge == self._merge and top is not None and top[:2] == entry[:2]:
            # 同一串連續調整：最上面那一筆改成「最早的 before → 這次的 after」
            self._undone.clear()
            if top[2] == entry[3]:  # 調回原樣：這一串等於沒改，整筆拿掉（下一筆另記）
                self._done.pop()
                self._merge = None
            else:
                self._done[-1] = (entry[0], entry[1], top[2], entry[3])
            return
        self._done.append(entry)
        if len(self._done) > self.limit:
            del self._done[0]
        self._undone.clear()
        self._merge = merge

    def mark(self):
        """
        現在的位置（E-14d2）：(做過幾筆, 最上面那一筆)。之後再比一次，一樣＝這中間沒有新的修改、也沒有復原過，
        可以照筆數退回去。
        """
        return len(self._done), (self._done[-1] if self._done else None)

    def can_undo(self):
        return bool(self._done)

    def can_redo(self):
        return bool(self._undone)

    def undo(self, cues):
        """回傳 (復原後的新清單, 改到的是第幾句)；沒得復原回傳 None。"""
        if not self._done:
            return None
        if self._done[-1][0] in ("tracks", "cuts"):
            raise ValueError("下一步是素材軌或剪點的修改：用 step_tracks()／step_cuts()")
        self._merge = None
        entry = self._done.pop()
        self._undone.append(entry)
        kind, index, before, _after = entry
        return _apply(cues, kind, index, before), _focus(index)

    def redo(self, cues):
        """回傳 (重做後的新清單, 改到的是第幾句)；沒得重做回傳 None。"""
        if not self._undone:
            return None
        if self._undone[-1][0] in ("tracks", "cuts"):
            raise ValueError("下一步是素材軌或剪點的修改：用 step_tracks(redo=True)／step_cuts(redo=True)")
        self._merge = None
        entry = self._undone.pop()
        self._done.append(entry)
        kind, index, _before, after = entry
        return _apply(cues, kind, index, after), _focus(index)


def _copy_cuts(cuts):
    """
    剪點的紀錄複本：手動剪點清單 [(開始, 結束)]（E-10a）；或 {"manual": 清單, "splits": 切點, "order": 片段排序}（E-10b 主片切點、
    E-10e 片段排序一起記，回傳 dict）。
    """
    if isinstance(cuts, dict):
        return {"manual": _copy_cuts(cuts.get("manual")), "splits": tuple(float(t) for t in cuts.get("splits") or ()),
                "order": tuple(float(t) for t in cuts.get("order") or ())}
    return tuple((float(s), float(e)) for s, e in (cuts or ()))


def _copy_tracks(tracks):
    return copy.deepcopy({kind: list(items) for kind, items in (tracks or {}).items()})


def _focus(index):
    """復原／重做後要選哪一句：整批的選第一句。"""
    return index[0] if isinstance(index, tuple) else index


def _apply(cues, kind, index, value):
    if kind == "block":
        # value＝(要拿掉幾句, 要放進去的那幾句)：復原拿掉後來放的、放回原本的；重做反過來
        count, items = value
        out = [dict(c) for c in cues]
        out[index:index + count] = [dict(c) for c in items]
        return out
    if kind == "split":
        # value 是一句（復原：拿掉切開的兩句、放回原本那句）或兩句（重做：拿掉原本那句、放切開的兩句）
        out = [dict(c) for c in cues]
        out[index:index + (3 - len(value))] = [dict(c) for c in value]
        return out
    if kind == "cue":
        out = [dict(c) for c in cues]
        if value is None:
            del out[index]
        else:
            out.insert(index, dict(value))
        return out
    if kind == "cues":
        out = [dict(c) for c in cues]
        for i, cue in zip(index, value):
            out[i] = dict(cue)
        return out
    if kind == "text":
        out = [dict(c) for c in cues]
        out[index]["text"] = value  # 復原回原本的樣子：不再整理一次（原本的可能本來就有空行）
        return out
    return with_times(cues, index, *value)


def backup_path(path):
    return path + BACKUP_SUFFIX


def save_cues(cues, path, backup=True):
    """
    把字幕存成 path（.srt 或 .vtt，依副檔名）。回傳 {"path": 存到哪, "backup": 備份檔
    或 None（這次沒有新做備份）}。寫法：同資料夾的暫存檔寫完再換名。
    """
    ext = os.path.splitext(path)[1].lower()
    builders = {".srt": exporter.cues_to_srt, ".vtt": exporter.cues_to_vtt}
    if ext not in builders:
        raise ValueError(f"只能存成 .srt 或 .vtt：{ext or '（沒有副檔名）'}")
    if not cues:
        raise ValueError("沒有可存的字幕")
    content = builders[ext](cues)
    made_backup = None
    if backup and os.path.exists(path) and not os.path.exists(backup_path(path)):
        shutil.copy2(path, backup_path(path))
        made_backup = backup_path(path)
    folder = os.path.dirname(os.path.abspath(path))
    fd, temp = tempfile.mkstemp(prefix=".saving-", suffix=ext, dir=folder)
    try:
        # 與 exporter.export 相同：文字模式、UTF-8（Windows 上換行是 CRLF）
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(content)
        os.replace(temp, path)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise
    return {"path": path, "backup": made_backup}
