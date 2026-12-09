# -*- coding: utf-8 -*-
"""
剪輯器 E-13c2：每個接縫各自的轉場（assemble.seam_plan；專案存檔 project._seam）。介面在 test_qt_seam_each.py。

1. 沒有 seams：跟以前一樣，整支同一種；type "" 或 None 全部硬切。
2. seams 用「下一段在原片從哪一秒開始」認接縫：改硬切、改別種、整支硬切只開一個；對不上的不管；秒數取到毫秒。
3. 吃掉的秒數（seam_durations）、剪完的主軌（apply_cuts）、剪後檢視（cut_preview）照每個接縫自己的。
4. 寫錯的種類、長度、格式拋 AssembleError（就算片子只有一段）。
5. 專案存檔：seams 照秒數排、同一個接縫留最後一筆、沒有就不寫；寫錯的拋 ProjectError。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from subtitle import assemble, project  # noqa: E402

failures = []


def check(name, cond, extra=""):
    print(("PASS" if cond else f"FAIL {extra}"), name)
    if not cond:
        failures.append(name)


def raises(fn, error=assemble.AssembleError):
    try:
        fn()
    except error:
        return True
    return False


keep = [(0.0, 4.0), (5.0, 9.0), (10.0, 14.0), (15.0, 19.0)]
main = {"main": [{"path": "x.mp4", "in": 0.0, "out": 20.0}]}


def kinds(transition):
    return [p and p["type"] for p in assemble.seam_plan(keep, transition)]


# ----- 1 -----
check("沒給：全部硬切", kinds(None) == [None] * 4)
check("整支溶接：第一段以外都溶接", kinds({"type": "dissolve", "duration": 0.5}) == [None, "dissolve", "dissolve", "dissolve"])
check("type 空的：全部硬切", kinds({"type": "", "duration": 0.5}) == [None] * 4)
check("長度大家一樣", all(p["duration"] == 0.7 for p in assemble.seam_plan(keep, {"type": "wipeleft", "duration": 0.7})[1:]))

# ----- 2 -----
mixed = {"type": "dissolve", "duration": 0.5, "seams": [{"at": 10.0, "type": ""}, {"at": 15.0, "type": "circleopen"}]}
check("個別改：一個硬切、一個圓形展開、其他跟整支", kinds(mixed) == [None, "dissolve", None, "circleopen"])
check("整支硬切、只開一個", kinds({"type": "", "duration": 0.5, "seams": [{"at": 5.0, "type": "slideleft"}]})
      == [None, "slideleft", None, None])
check("對不上的接縫不管", kinds({"type": "", "duration": 0.5, "seams": [{"at": 6.0, "type": "slideleft"}]}) == [None] * 4)
check("秒數取到毫秒（浮點誤差也認得）",
      kinds({"type": "", "duration": 0.5, "seams": [{"at": 15.0002, "type": "fadewhite"}]}) == [None, None, None, "fadewhite"])
check("第一段不會有轉場（at 對到第一段也一樣）",
      kinds({"type": "", "duration": 0.5, "seams": [{"at": 0.0, "type": "fadewhite"}]}) == [None] * 4)
check("seam_key 取到毫秒", assemble.seam_key(1.23456) == 1.235 and assemble.seam_key(2) == 2.0)

# ----- 3 -----
d = assemble.seam_durations(main, keep, mixed)
check("吃掉的秒數照每個接縫", d == [0.0, 0.5, 0.0, 0.5], str(d))
cut = assemble.apply_cuts(main, keep, mixed)
check("剪完的主軌：每段帶自己的轉場",
      [c.get("transition") for c in cut["main"]]
      == [None, {"type": "dissolve", "duration": 0.5}, None, {"type": "circleopen", "duration": 0.5}],
      str([c.get("transition") for c in cut["main"]]))
check("剪後長度只少掉有轉場的接縫", abs(assemble.main_duration(cut) - (16.0 - 1.0)) < 1e-6,
      str(assemble.main_duration(cut)))
view = assemble.cut_preview(main, keep, mixed)
check("剪後檢視：硬切的接縫不重疊", [m[0] for m in view["main"]] == [0.0, 3.5, 7.5, 11.0], str(view["main"]))
plain = {"type": "dissolve", "duration": 0.5}
check("沒有 seams 時跟以前一模一樣", assemble.seam_durations(main, keep, plain) == [0.0, 0.5, 0.5, 0.5]
      and assemble.apply_cuts(main, keep, plain) == assemble.apply_cuts(main, keep, dict(plain, seams=[])))
short = [(0.0, 4.0), (5.0, 5.2), (10.0, 14.0)]
check("太短放不下的照舊改硬切", assemble.seam_durations(main, short, {"type": "", "duration": 0.5,
                                                              "seams": [{"at": 5.0, "type": "dissolve"}]})
      == [0.0, 0.0, 0.0])

# ----- 4 -----
check("不認得的整支種類", raises(lambda: assemble.seam_plan(keep, {"type": "zoom", "duration": 0.5})))
check("不認得的個別種類", raises(lambda: assemble.seam_plan(keep, {"type": "", "duration": 0.5,
                                                             "seams": [{"at": 5.0, "type": "zoom"}]})))
check("長度超出範圍", raises(lambda: assemble.seam_plan(keep, {"type": "", "duration": 9.0,
                                                          "seams": [{"at": 5.0, "type": "dissolve"}]})))
check("只有一段也照樣檢查", raises(lambda: assemble.seam_plan([(0.0, 4.0)], {"type": "zoom", "duration": 0.5}))
      and raises(lambda: assemble.seam_plan([(0.0, 4.0)], {"type": "", "duration": 0.5,
                                                           "seams": [{"at": 1.0, "type": "zoom"}]})))
check("at 不是數字", raises(lambda: assemble.seam_plan(keep, {"type": "", "seams": [{"at": "5", "type": "dissolve"}]}))
      and raises(lambda: assemble.seam_plan(keep, {"type": "", "seams": [{"at": True, "type": "dissolve"}]}))
      and raises(lambda: assemble.seam_plan(keep, {"type": "", "seams": [{"at": float("nan"), "type": "dissolve"}]})))
check("seams 不是清單、transition 不是 dict", raises(lambda: assemble.seam_plan(keep, {"type": "", "seams": "x"}))
      and raises(lambda: assemble.seam_plan(keep, "dissolve")))

# ----- 5 -----
saved = project._seam({"type": "dissolve", "duration": 0.5,
                       "seams": [{"at": 15, "type": "wipeleft"}, {"at": 5.00004, "type": ""}, {"at": 15.0, "type": "fadewhite"}]})
check("存檔：照秒數排、同一個接縫留最後一筆", saved == {"type": "dissolve", "duration": 0.5,
                                          "seams": [{"at": 5.0, "type": ""}, {"at": 15.0, "type": "fadewhite"}]}, str(saved))
check("沒有個別接縫就不寫 seams（舊專案原樣）", project._seam({"type": "", "duration": 0.5}) == {"type": "", "duration": 0.5}
      and project._seam({"type": "", "duration": 0.5, "seams": []}) == {"type": "", "duration": 0.5})
check("存檔寫錯的拋 ProjectError",
      raises(lambda: project._seam({"type": "", "seams": [{"at": 1, "type": "zoom"}]}), project.ProjectError)
      and raises(lambda: project._seam({"type": "", "seams": [{"at": -1, "type": ""}]}), project.ProjectError)
      and raises(lambda: project._seam({"type": "", "seams": [{"at": "x", "type": ""}]}), project.ProjectError)
      and raises(lambda: project._seam({"type": "", "seams": {"at": 1}}), project.ProjectError)
      and raises(lambda: project._seam({"type": "", "seams": [5]}), project.ProjectError))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("每個接縫各自的轉場（E-13c2）規則測試全數通過。")
