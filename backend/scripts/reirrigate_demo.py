"""低洼田积水复灌 HTTP 全链路演示脚本（仅用标准库）。

用法：WORKBENCH_DB=... 启动 uvicorn 后：
    .venv/bin/python -I scripts/reirrigate_demo.py
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8011"
FIELD = "FIEL-0801"
PASS = 0
FAIL = 0


def call(method: str, path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:  # pragma: no cover - 演示用
        return {"ok": False, "http_error": exc.code, "detail": exc.read().decode()}


def check(label: str, condition: bool, detail: object = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✅ {label}")
    else:
        FAIL += 1
        print(f"  ❌ {label} :: {detail}")


def main() -> int:
    print("== 1. 两段录入 8 厘米积水上限阈值 ==")
    rule_ids = {}
    for segment in ("甲段", "乙段"):
        r = call("POST", "/api/reirrigate/thresholds",
                 {"田块编号": FIELD, "地段名称": segment, "积水上限厘米": 8})
        rule_ids[segment] = r["entry"]["id"]
        call("POST", f"/api/reirrigate/thresholds/{rule_ids[segment]}/submit", {})
        c = call("POST", f"/api/reirrigate/thresholds/{rule_ids[segment]}/confirm", {})
        check(f"{segment}阈值已确认=8厘米", c["entry"]["积水上限厘米"] == 8)
    dup = call("POST", "/api/reirrigate/thresholds",
               {"田块编号": FIELD, "地段名称": "甲段", "积水上限厘米": 9})
    check("同地段重复录入被拒", dup["ok"] is False, dup)

    print("== 2. 甲乙段各实测 7 厘米出具核定单并确认 ==")
    dockets = {}
    for segment in ("甲段", "乙段"):
        r = call("POST", "/api/reirrigate/forms",
                 {"田块编号": FIELD, "地段名称": segment, "实测积水厘米": 7})
        fid = r["entry"]["id"]
        check(f"{segment}阈值判定符合复灌(7<8)", r["entry"]["阈值判定"] == "符合复灌")
        call("POST", f"/api/reirrigate/forms/{fid}/submit", {})
        call("POST", f"/api/reirrigate/forms/{fid}/confirm", {})
        dockets[segment] = r["entry"]["单据编号"]

    print("== 3. 灌溉端接收核定单生成原联 ==")
    yuanlian = {}
    for segment in ("甲段", "乙段"):
        r = call("POST", "/api/reirrigate/sync", {"核定单编号": dockets[segment]})
        sid = r["entry"]["id"]
        yuanlian[segment] = r["entry"]["原联编号"]
        call("POST", f"/api/reirrigate/sync/{sid}/confirm", {})
    check("甲段原联与乙段原联编号不同", yuanlian["甲段"] != yuanlian["乙段"], yuanlian)

    print("== 4. 甲段凭原联开闸实放 6 方 ==")
    gate = call("POST", "/api/reirrigate/gates",
                {"原联编号": yuanlian["甲段"], "实放水量方": 6, "幂等键": "REQ-A"})
    check("甲段开闸成功", gate["ok"] and gate["idempotent_replay"] is False, gate)
    receipt_a = gate["receipt"]
    check("回执留存实测7/上限8/实放6与办理时间",
          receipt_a["实测积水厘米"] == 7 and receipt_a["阈值上限厘米"] == 8
          and receipt_a["实放水量方"] == 6 and bool(receipt_a["办理时间"]), receipt_a)

    print("== 5. 同次开闸请求重试，实放只记一次 ==")
    replay = call("POST", "/api/reirrigate/gates",
                  {"原联编号": yuanlian["甲段"], "实放水量方": 6, "幂等键": "REQ-A"})
    check("重试命中幂等回放", replay["ok"] and replay["idempotent_replay"] is True, replay)
    receipt_count = call("GET", "/api/irrreceipt?size=200")["total"]
    check("放水回执仅 1 条", receipt_count == 1, receipt_count)

    print("== 6. 乙段补报 9 厘米更正并提交（田块端有答复、灌溉端未更新）==")
    corr = call("POST", "/api/reirrigate/corrections",
                {"原联编号": dockets["乙段"], "实测积水厘米": 9, "更正原因": "补测积水上涨"})
    check("更正单已提交待确认", corr["entry"]["status"] == "待更正", corr)
    mid = call("GET", f"/api/reirrigate/compare/{yuanlian['乙段']}")
    check("田块端=待更正", mid["田块端状态"] == "待更正", mid)
    check("灌溉端仍=已同步（未收到状态更新）", mid["灌溉端状态"] == "已同步", mid)
    check("更正尚未确认", mid["更正是否已确认"] is False)
    check("原联此刻仍可办理开闸", mid["是否可开闸"] is True, mid)
    check("对照能说明待核原因", any("待核" in x for x in mid["原因说明"]), mid["原因说明"])

    print("== 7. 田块登记确认 9 厘米更正 ==")
    cc = call("POST", f"/api/reirrigate/corrections/{corr['entry']['id']}/confirm", {})
    check("更正确认成功", cc["ok"], cc)
    done = call("GET", f"/api/reirrigate/compare/{yuanlian['乙段']}")
    check("田块端原联已作废", done["田块端状态"] == "已作废", done)
    check("灌溉端原联已失效", done["灌溉端状态"] == "已失效", done)
    check("更正已确认", done["更正是否已确认"] is True)
    check("原联不可再开闸", done["是否可开闸"] is False)
    check("能说明不能使用的原因", any("不能再新增实放" in x for x in done["原因说明"]), done["原因说明"])
    blocked = call("POST", "/api/reirrigate/gates",
                   {"原联编号": yuanlian["乙段"], "实放水量方": 5, "幂等键": "REQ-B-OLD"})
    check("乙段原联新增实放被拦截", blocked["ok"] is False, blocked)
    check("拦截后回执仍只有甲段 1 条", call("GET", "/api/irrreceipt?size=200")["total"] == 1)

    print("== 8. 乙段补测 7 厘米，按新核定才可登记实放 ==")
    nf = call("POST", "/api/reirrigate/forms",
              {"田块编号": FIELD, "地段名称": "乙段", "实测积水厘米": 7})
    nid = nf["entry"]["id"]
    call("POST", f"/api/reirrigate/forms/{nid}/submit", {})
    call("POST", f"/api/reirrigate/forms/{nid}/confirm", {})
    ns = call("POST", "/api/reirrigate/sync", {"核定单编号": nf["entry"]["单据编号"]})
    call("POST", f"/api/reirrigate/sync/{ns['entry']['id']}/confirm", {})
    new_yl = ns["entry"]["原联编号"]
    ng = call("POST", "/api/reirrigate/gates",
              {"原联编号": new_yl, "实放水量方": 5, "幂等键": "REQ-B-NEW"})
    check("按新核定开闸成功", ng["ok"], ng)
    ng_retry = call("POST", "/api/reirrigate/gates",
                    {"原联编号": new_yl, "实放水量方": 5, "幂等键": "REQ-B-NEW"})
    check("新核定同次请求重试仍幂等", ng_retry["idempotent_replay"] is True, ng_retry)

    print("== 9. 历史回执与台账核对 ==")
    receipts = call("GET", "/api/irrreceipt?size=200")["items"]
    check("回执共 2 条（甲6方/乙5方）", len(receipts) == 2, receipts)
    by_segment = {r["地段名称"]: r for r in receipts}
    check("甲段历史回执仍为实测7/上限8/6方",
          by_segment["甲段"]["实测积水厘米"] == 7
          and by_segment["甲段"]["阈值上限厘米"] == 8
          and by_segment["甲段"]["实放水量方"] == 6, by_segment["甲段"])
    check("乙段新回执为实测7/上限8/5方",
          by_segment["乙段"]["实放水量方"] == 5, by_segment["乙段"])

    print("== 10. 既有模块与新模块通用资源接口回归 ==")
    for module in ("field", "irrigate", "fieldrule", "reirrform", "irrisync", "irrgate"):
        page = call("GET", f"/api/{module}?size=5")
        check(f"GET /api/{module} 正常返回", "items" in page, page)
    overview = call("GET", "/api/overview")
    check("运营概览可读", "cards" in overview, overview)

    print(f"\n结果：通过 {PASS} 项，失败 {FAIL} 项")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
