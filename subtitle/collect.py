# -*- coding: utf-8 -*-
"""
把素材收進專案資料夾（剪輯器 E-13a1c）：專案用到的檔案（主片、字幕檔、疊加與音樂軌、素材庫）複製到專案檔旁邊的
「素材」資料夾，專案改指那一份。整個專案資料夾搬到別台電腦也打得開（專案檔記的是相對路徑）。

已經在專案資料夾裡（含子資料夾）的不複製；找不到的列出來、不動。同一個檔用在好幾個地方只複製一次；
不同的檔同名就加編號。只放規則與檔案複製（零 GUI 依賴、不 import config）。
"""
import copy
import os
import shutil

FOLDER = "素材"


def used_files(state):
    """專案用到的檔案：[(哪裡, 路徑)]，照主片、字幕檔、疊加軌、音樂軌、素材庫的順序（同一個檔會出現好幾次）。"""
    out = []
    if state.get("media"):
        out.append(("主片", state["media"]))
    if state.get("subtitles"):
        out.append(("字幕檔", state["subtitles"]))
    names = {"overlays": "疊加軌", "music": "音樂軌"}
    for kind, label in names.items():
        for i, item in enumerate((state.get("tracks") or {}).get(kind) or [], 1):
            if item.get("path"):
                out.append((f"{label}第 {i} 段", item["path"]))
    for i, path in enumerate(state.get("bin") or [], 1):
        out.append((f"素材庫第 {i} 個", path))
    return out


def _key(path):
    return os.path.normcase(os.path.realpath(path))


def inside(path, folder):
    """path 在 folder 裡面（含子資料夾）嗎？"""
    root = _key(folder)
    return _key(path).startswith(root.rstrip(os.sep) + os.sep)


def plan(state, project_path, exists=os.path.isfile, size_of=os.path.getsize, taken=os.path.exists):
    """
    要複製哪些：{"copy": [{"src", "dest", "size", "where"}], "inside": [路徑], "missing": [(哪裡, 路徑)]}。
    同一個檔只算一次（where 寫第一次用到的地方）；目的地已經有同名的檔就加編號（不覆蓋）。
    """
    base = os.path.dirname(os.path.abspath(project_path))
    folder = os.path.join(base, FOLDER)
    out = {"copy": [], "inside": [], "missing": []}
    seen, names = set(), set()
    for where, path in used_files(state):
        path = os.path.abspath(path)
        key = _key(path)
        if key in seen:
            continue
        seen.add(key)
        if not exists(path):
            out["missing"].append((where, path))
            continue
        if inside(path, base):
            out["inside"].append(path)
            continue
        stem, ext = os.path.splitext(os.path.basename(path))
        name, n = stem + ext, 1
        while name.lower() in names or taken(os.path.join(folder, name)):
            n += 1
            name = f"{stem} ({n}){ext}"
        names.add(name.lower())
        out["copy"].append({"src": path, "dest": os.path.join(folder, name), "size": size_of(path), "where": where})
    return out


def total_size(planned):
    return sum(item["size"] for item in planned["copy"])


def size_label(size):
    """位元組 → 「12.3 MB」這種寫法。"""
    size = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def copy_files(planned, copier=shutil.copy2):
    """照計畫複製。回傳 (原路徑 → 新路徑, 失敗的 [(原路徑, 原因)])；失敗的那幾個專案照舊指原檔。"""
    mapping, failed = {}, []
    for item in planned["copy"]:
        try:
            os.makedirs(os.path.dirname(item["dest"]), exist_ok=True)
            copier(item["src"], item["dest"])
        except OSError as exc:
            failed.append((item["src"], str(exc)))
            continue
        mapping[_key(item["src"])] = item["dest"]
    return mapping, failed


def retarget(state, mapping):
    """專案狀態裡的路徑換成複製過去的那一份（不改傳進來的）。mapping 的鍵是 copy_files 給的。"""
    out = copy.deepcopy(state)

    def swap(path):
        return mapping.get(_key(os.path.abspath(path)), path) if path else path

    out["media"] = swap(out.get("media", ""))
    out["subtitles"] = swap(out.get("subtitles", ""))
    for items in (out.get("tracks") or {}).values():
        for item in items:
            item["path"] = swap(item.get("path", ""))
    out["bin"] = [swap(p) for p in out.get("bin") or []]
    return out
