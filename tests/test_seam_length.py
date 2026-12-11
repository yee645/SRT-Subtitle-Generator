# -*- coding: utf-8 -*-
"""
剪輯器 E-13c3b1：每個接縫各自的轉場長度（assemble.seam_plan 的 seams 每一項可以帶 "duration"；
專案存檔 project._seam）。介面在 E-13c3b2。

1. 沒帶 duration 的接縫跟整支一樣長（舊專案原樣）；帶了就用自己的。
2. 吃掉的秒數（seam_durations）、剪完的主軌（apply_cuts）照每個接縫自己的長度；放不下的照舊縮短或改硬切。
3. 長度超出範圍、不是數字拋 AssembleError；硬切的接縫不管長度；整支硬切時個別開的接縫用自己的長度檢查。
4. 專案存檔：duration 取到毫秒、照樣排序；沒帶就不寫；超出範圍或不是數字拋 ProjectError。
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
mixed = {"type": "dissolve", "duration": 0.5,
         "seams": [{"at": 5.0, "type": "wipeleft", "duration": 1.2}, {"at": 10.0, "type": "dissolve"},
                   {"at": 15.0, "type": "", "duration": 1.5}]}

# ----- 1 -----
plan = assemble.seam_plan(keep, mixed)
check("帶 duration 的接縫用自己的", plan[1] == {"type": "wipeleft", "duration": 1.2}, str(plan))
check("沒帶的跟整支一樣", plan[2] == {"type": "dissolve", "duration": 0.5}, str(plan))
check("硬切的還是硬切", plan[0] is None and plan[3] is None, str(plan))
plain = {"type": "dissolve", "duration": 0.5}
check("沒有 seams 時跟以前一模一樣", [p and p["duration"] for p in assemble.seam_plan(keep, plain)] == [None, 0.5, 0.5, 0.5])
check("個別種類沒帶長度＝整支長度", assemble.seam_plan(keep, {"type": "", "duration": 0.8, "seams": [
    {"at": 10.0, "type": "fadewhite"}]})[2] == {"type": "fadewhite", "duration": 0.8})

# ----- 2 -----
d = assemble.seam_durations(main, keep, mixed)
check("吃掉的秒數照各自的長度", d == [0.0, 1.2, 0.5, 0.0], str(d))
cut = assemble.apply_cuts(main, keep, mixed)
trans = [c.get("transition") for c in cut["main"]]
check("剪完的主軌帶各自的轉場", trans == [None, {"type": "wipeleft", "duration": 1.2},
                                     {"type": "dissolve", "duration": 0.5}, None], str(trans))
check("剪完的片長少掉各自的秒數", abs(sum(c["out"] - c["in"] for c in cut["main"]) - 1.7 - (16.0 - 1.7)) < 1e-6
      and abs(assemble.cut_time(19.0, keep, d) - (16.0 - 1.7)) < 1e-6)
short = [(0.0, 4.0), (5.0, 6.0)]
check("太長放不下的照舊縮到放得下", assemble.seam_durations(main, short, {"type": "", "duration": 0.5, "seams": [
    {"at": 5.0, "type": "dissolve", "duration": 3.0}]})[1] == round((1.0 - assemble.MIN_CLIP) / 2.0, 3))

# ----- 3 -----
check("個別長度超出範圍", raises(lambda: assemble.seam_plan(keep, {"type": "", "duration": 0.5, "seams": [
    {"at": 5.0, "type": "dissolve", "duration": 9.0}]})))
check("個別長度太短", raises(lambda: assemble.seam_plan(keep, {"type": "", "duration": 0.5, "seams": [
    {"at": 5.0, "type": "dissolve", "duration": 0.0}]})))
check("個別長度不是數字", raises(lambda: assemble.seam_plan(keep, {"type": "", "duration": 0.5, "seams": [
    {"at": 5.0, "type": "dissolve", "duration": "1"}]})))
check("硬切的接縫不管長度", assemble.seam_plan(keep, {"type": "", "duration": 9.0, "seams": [
    {"at": 5.0, "type": ""}]}) == [None] * 4
      and assemble.seam_plan(keep, {"type": "dissolve", "duration": 0.5, "seams": [
          {"at": 5.0, "type": "", "duration": 99}]})[1] is None)
check("整支長度錯、個別帶對的長度照樣可以", assemble.seam_plan(keep, {"type": "", "duration": 9.0, "seams": [
    {"at": 5.0, "type": "dissolve", "duration": 1.0}]})[1] == {"type": "dissolve", "duration": 1.0})
check("只有一段也照樣檢查", raises(lambda: assemble.seam_plan([(0.0, 4.0)], {"type": "", "duration": 0.5, "seams": [
    {"at": 1.0, "type": "dissolve", "duration": 9.0}]})))

# ----- 4 -----
saved = project._seam({"type": "dissolve", "duration": 0.5, "seams": [
    {"at": 15, "type": "wipeleft", "duration": 1.23456}, {"at": 5, "type": ""}]})
check("存檔：長度取到毫秒、照秒數排、沒帶就不寫", saved == {"type": "dissolve", "duration": 0.5, "seams": [
    {"at": 5.0, "type": ""}, {"at": 15.0, "type": "wipeleft", "duration": 1.235}]}, str(saved))
check("存檔後再讀一樣", project._seam(saved) == saved)
check("存檔寫錯的拋 ProjectError",
      raises(lambda: project._seam({"type": "", "seams": [{"at": 1, "type": "dissolve", "duration": 9}]}), project.ProjectError)
      and raises(lambda: project._seam({"type": "", "seams": [{"at": 1, "type": "dissolve", "duration": 0}]}), project.ProjectError)
      and raises(lambda: project._seam({"type": "", "seams": [{"at": 1, "type": "dissolve", "duration": "x"}]}),
                 project.ProjectError))

print()
if failures:
    print(f"失敗 {len(failures)} 項：{', '.join(failures)}")
    sys.exit(1)
print("每個接縫各自的轉場長度（E-13c3b1）規則測試全數通過。")
