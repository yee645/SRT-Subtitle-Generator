# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3a：左側「效果」區的規則（subtitle/effectdrop.py）。

1. 轉場清單：硬切＋ assemble 的八種，名稱與說明照現有的，代號不重複。
2. 拖曳資料：每一種都能來回（E-13e2b 起畫面特效也是）；別的程式的字串、壞掉的位元組、不認得的種類或代號都當沒拖東西；encode 不收不認得的。
2b. 畫面特效（E-13e2b）：清單十種照 vfx；放下的地方——畫面軌＝主片、疊加軌＝那一秒的那一段（後加的在上面），
   疊加軌空的地方與其他列不收。
3. 找接縫：放在剪掉的那一塊上、或離它不到 tolerance 秒都算；第一段前、段中間不算；兩個都近取最近的；
   沒有剪點（只有一段）、壞的數字回傳 None；接縫的鍵跟 assemble.seam_key 一樣。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from subtitle import assemble, vfx  # noqa: E402
from subtitle import effectdrop as fd  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


# ----- 1 -----
codes = [c for c, _n, _t in fd.TRANSITION_ITEMS]
check("硬切在最前面、再來是八種轉場", codes == [""] + list(assemble.TRANSITIONS), codes)
check("名稱照 assemble", all(fd.TRANSITION_NAMES[c] == assemble.TRANSITIONS[c][0] for c in assemble.TRANSITIONS))
check("說明照 assemble、每一種都有", all(t for _c, _n, t in fd.TRANSITION_ITEMS)
      and all(dict((c, t) for c, _n, t in fd.TRANSITION_ITEMS)[c] == assemble.TRANSITION_TIPS[c] for c in assemble.TRANSITIONS))

# ----- 2 -----
for code in codes:
    check(f"來回：{code or '硬切'}", fd.decode(fd.encode("transition", code)) == ("transition", code))
check("字串也收", fd.decode("transition:dissolve") == ("transition", "dissolve"))
for bad in (b"", b"dissolve", b"transition:nope", b"vfx:nope", b"vfx:dissolve", b"transition:mono", b"\xff\xfe", "file:///C:/a.mp4", None, 5,
            b"transition:" + b"x" * 100):
    check(f"不認得：{bad!r:.30}", fd.decode(bad) is None)
for kind, code in (("transition", "nope"), ("vfx", "dissolve"), ("", ""), ("other", "mono")):
    try:
        fd.encode(kind, code)
        check(f"encode 不收：{kind}:{code}", False)
    except ValueError:
        check(f"encode 不收：{kind}:{code}", True)

# ----- 2b（E-13e2b：畫面特效）-----
vcodes = [c for c, _n, _t in fd.VFX_ITEMS]
check("特效清單：十種、照 vfx 的順序", vcodes == list(vfx.KINDS), vcodes)
check("特效名稱與說明照 vfx", all(n == vfx.KINDS[c] and t == vfx.TIPS[c] for c, n, t in fd.VFX_ITEMS))
for code in vcodes:
    check(f"來回：特效 {code}", fd.decode(fd.encode("vfx", code)) == ("vfx", code))
ov = [{"path": "a.png", "at": 1.0, "duration": 4.0}, {"path": "b.png", "at": 3.0, "duration": 2.0}]
check("畫面軌＝主片", fd.vfx_target("thumbs", 2.0, ov, 10) == ("main", -1))
check("疊加軌上有東西：那一段", fd.vfx_target("overlays", 1.5, ov, 10) == ("overlays", 0))
check("重疊：後加的在上面", fd.vfx_target("overlays", 3.5, ov, 10) == ("overlays", 1))
check("疊加軌上空的地方：不收", fd.vfx_target("overlays", 7.0, ov, 10) is None)
check("其他列：不收", all(fd.vfx_target(r, 2.0, ov, 10) is None for r in ("cues", "cuts", "music", "ruler", "")))
check("壞的秒數：不收", fd.vfx_target("overlays", "x", ov, 10) is None)
check("沒有疊加：不收", fd.vfx_target("overlays", 2.0, [], 10) is None)

# ----- 3 -----
keep = [(0.0, 3.0), (4.0, 7.0), (7.5, 10.0)]
hit = fd.seam_hit(keep, 3.5)
check("放在剪掉的那一塊上：第 1 個接縫", hit == {"index": 1, "at": assemble.seam_key(4.0), "gap": (3.0, 4.0)}, hit)
check("剛好在邊上也算", fd.seam_hit(keep, 3.0)["index"] == 1 and fd.seam_hit(keep, 4.0)["index"] == 1)
check("段中間不算", fd.seam_hit(keep, 5.5, 0.2) is None)
check("差一點、在容許內算", fd.seam_hit(keep, 4.15, 0.2)["index"] == 1 and fd.seam_hit(keep, 2.85, 0.2)["index"] == 1)
check("超過容許不算", fd.seam_hit(keep, 4.3, 0.2) is None)
check("第 2 個接縫", fd.seam_hit(keep, 7.2)["at"] == assemble.seam_key(7.5))
check("兩個都近取最近的", fd.seam_hit(keep, 7.05, 5)["index"] == 2 and fd.seam_hit(keep, 6.0, 5)["index"] == 2
      and fd.seam_hit(keep, 5.2, 5)["index"] == 1, str(fd.seam_hit(keep, 5.2, 5)))
check("第一段前面不算", fd.seam_hit(keep, 0.0, 0.1) is None)
check("沒有剪點（只有一段）", fd.seam_hit([(0.0, 10.0)], 5.0, 9) is None and fd.seam_hit([], 1.0) is None
      and fd.seam_hit(None, 1.0) is None)
check("壞的數字", fd.seam_hit(keep, "x") is None and fd.seam_hit(keep, 3.5, "y") is None)
check("負的容許當 0", fd.seam_hit(keep, 4.1, -1) is None)
touching = [(0.0, 3.0), (3.0, 6.0)]
check("沒有剪掉的空隙（分割的接縫）照樣找得到", fd.seam_hit(touching, 3.05, 0.1)["at"] == assemble.seam_key(3.0))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("效果區（E-13c3a）規則測試全數通過。")
