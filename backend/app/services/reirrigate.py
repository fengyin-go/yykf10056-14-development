"""低洼田积水复灌领域模块。

本文件承载一条独立业务链路，覆盖题述的两侧（田块登记端 / 灌溉安排端）：

- ``fieldrule``  田块积水上限规则（农技员为同一田块的甲段、乙段分别录入阈值）
- ``reirrform``  复灌核定单（农技员按实测出具；更正单确认后原联作废）
- ``irrisync``   灌溉端核定同步联（灌溉端对账田块端的镜像，存在同步延迟）
- ``irrgate``    开闸请求（管水员凭原联办理，幂等重试）
- ``irrreceipt`` 放水回执（留存开闸当时的实测、阈值快照与实际办理时间）

通用登记/列表仍走 ``BaseModuleService`` 骨架；状态流转与跨模块校验全部收敛在
``ReirrigateDomain``，路由层不做业务判断。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 各业务单据的编号前缀。
RULE_PREFIX = "RULE"
FORM_PREFIX = "FGD"      # 复灌核定单（Field re-irriGation Docket）
CORRECT_PREFIX = "GZ"    # 更正单（GengZheng）
SYNC_PREFIX = "YL"       # 灌溉端原联（YuanLian）
GATE_PREFIX = "KZ"       # 开闸请求（KaiZha）
RECEIPT_PREFIX = "HZ"    # 放水回执（HuiZhi）


def _now() -> str:
    """实际办理时间：统一到秒，回执与状态留痕共用。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _next_doc(prefix: str, module: str, field_name: str) -> str:
    """按模块内既有编号生成下一张单据号，形如 FGD-0002。"""
    rows = store.rows(module)
    serial = max((int(str(r.get(field_name, "")).split("-")[-1]) for r in rows
                  if str(r.get(field_name, "")).startswith(prefix + "-")), default=0) + 1
    return f"{prefix}-{serial:04d}"


class FieldRuleService(BaseModuleService):
    """田块积水上限规则：每个田块的每个地段一条已确认阈值。"""

    MODULE = "fieldrule"
    ENTITY = "积水上限规则"
    OPERATION_TERM = "录入阈值"
    LIST_FIELDS = [
        "规则编号", "田块编号", "地段名称", "积水上限厘米",
        "负责人", "登记编号", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["田块编号", "地段名称", "积水上限厘米"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"录入阈值": "草稿", "提交确认": "待确认", "确认规则": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]


class ReirrFormService(BaseModuleService):
    """复灌核定单与更正单（田块登记端，农技员办理）。"""

    MODULE = "reirrform"
    ENTITY = "复灌核定单"
    OPERATION_TERM = "出具核定单"
    LIST_FIELDS = [
        "单据编号", "单据类型", "田块编号", "地段名称", "实测积水厘米",
        "阈值上限厘米", "阈值判定", "原联编号", "关联更正单", "负责人",
        "登记编号", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["田块编号", "地段名称", "实测积水厘米", "阈值上限厘米"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "待更正", "已作废"]
    ACTION_RULES = {
        "出具核定单": "草稿",
        "提交确认": "待确认",
        "确认核定": "已确认",
        "提交更正": "待更正",
        "确认更正": "已作废",
        "撤回记录": "已作废",
    }
    NEGATIVE_ACTIONS = ["提交更正", "确认更正", "撤回记录"]


class IrriSyncService(BaseModuleService):
    """灌溉端核定同步联：田块端已确认核定单在灌溉安排端的对账镜像。"""

    MODULE = "irrisync"
    ENTITY = "核定同步联"
    OPERATION_TERM = "接收核定"
    LIST_FIELDS = [
        "原联编号", "田块编号", "地段名称", "实测积水厘米", "阈值上限厘米",
        "核定单编号", "同步版本", "负责人", "登记编号", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["田块编号", "地段名称", "原联编号", "核定单编号"]
    STATUS_ORDER = ["待同步", "已同步", "待核", "已失效", "已实放"]
    ACTION_RULES = {
        "接收核定": "待同步",
        "确认接收": "已同步",
        "标记待核": "待核",
        "标记失效": "已失效",
        "登记实放": "已实放",
    }
    NEGATIVE_ACTIONS = ["标记待核", "标记失效"]


class IrrGateService(BaseModuleService):
    """开闸请求与放水回执（灌溉安排端，管水员办理）。"""

    MODULE = "irrgate"
    ENTITY = "开闸请求"
    OPERATION_TERM = "发起开闸"
    LIST_FIELDS = [
        "开闸单号", "田块编号", "地段名称", "关联原联", "实测积水厘米",
        "阈值上限厘米", "申请水量方", "幂等键", "开闸时间", "放水回执号",
        "负责人", "登记编号", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["田块编号", "地段名称", "关联原联", "幂等键"]
    STATUS_ORDER = ["草稿", "已开闸", "已驳回"]
    ACTION_RULES = {"发起开闸": "已开闸", "驳回开闸": "已驳回"}
    NEGATIVE_ACTIONS = ["驳回开闸"]


class IrrReceiptService(BaseModuleService):
    """放水回执：一旦生成即不可变，历史回执保留开闸当时的实测与阈值。"""

    MODULE = "irrreceipt"
    ENTITY = "放水回执"
    OPERATION_TERM = "出具回执"
    LIST_FIELDS = [
        "回执编号", "开闸单号", "田块编号", "地段名称", "关联原联",
        "实测积水厘米", "阈值上限厘米", "实放水量方", "办理时间",
        "负责人", "登记编号", "生效版本", "备注说明",
    ]
    REQUIRED_FIELDS = ["开闸单号", "田块编号", "地段名称", "实放水量方"]
    STATUS_ORDER = ["已留存"]
    ACTION_RULES = {"出具回执": "已留存"}
    NEGATIVE_ACTIONS = []


class ReirrigateDomain:
    """积水复灌跨模块领域逻辑：田块端与灌溉端的全部状态流转都在这里。"""

    RULE_MODULE = "fieldrule"
    FORM_MODULE = "reirrform"
    SYNC_MODULE = "irrisync"
    GATE_MODULE = "irrgate"
    RECEIPT_MODULE = "irrreceipt"

    # ---------- 基础工具 ----------

    @staticmethod
    def _find(module: str, entry_id: int) -> dict[str, Any] | None:
        return store.find(module, entry_id)

    @staticmethod
    def _active_rule(field_code: str, segment: str) -> dict[str, Any] | None:
        """取某田块某地段当前有效（未撤回）的阈值规则。"""
        for rule in store.rows(ReirrigateDomain.RULE_MODULE):
            if (rule.get("田块编号") == field_code and rule.get("地段名称") == segment
                    and rule.get("status") != "已撤回"):
                return rule
        return None

    @staticmethod
    def _form_by_docket(docket_no: str) -> dict[str, Any] | None:
        return next(
            (r for r in store.rows(ReirrigateDomain.FORM_MODULE)
             if r.get("单据编号") == docket_no and r.get("单据类型") == "复灌核定单"),
            None,
        )

    @staticmethod
    def _sync_by_docket(docket_no: str) -> dict[str, Any] | None:
        return next(
            (r for r in store.rows(ReirrigateDomain.SYNC_MODULE)
             if r.get("核定单编号") == docket_no),
            None,
        )

    @staticmethod
    def _sync_by_yuanlian(yuanlian_no: str) -> dict[str, Any] | None:
        return next(
            (r for r in store.rows(ReirrigateDomain.SYNC_MODULE)
             if r.get("原联编号") == yuanlian_no),
            None,
        )

    # ---------- 田块端：积水上限规则（两段录入） ----------

    def set_threshold(self, field_code: str, segment: str, limit_cm: float,
                      technician: str = "") -> dict[str, Any]:
        """农技员为某田块的某地段录入积水上限阈值（先落草稿）。"""
        with store.edit(self.RULE_MODULE):
            if self._active_rule(field_code, segment) is not None:
                return {"ok": False, "message": f"{field_code} {segment} 的积水上限规则已存在，不能重复录入"}
            if limit_cm <= 0:
                return {"ok": False, "message": "积水上限必须为正数"}
            rows = store.rows(self.RULE_MODULE)
            rule_no = _next_doc(RULE_PREFIX, self.RULE_MODULE, "规则编号")
            entry = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "规则编号": rule_no,
                "田块编号": field_code,
                "地段名称": segment,
                "积水上限厘米": limit_cm,
                "负责人": technician,
                "登记编号": rule_no,
                "生效版本": "v1",
                "备注说明": "",
                "status": "草稿",
                "pending": True,
                "abnormal": False,
            }
            rows.append(entry)
            return {"ok": True, "message": f"{field_code} {segment} 积水上限 {limit_cm} 厘米已录入草稿", "entry": entry}

    def submit_threshold(self, rule_id: int) -> dict[str, Any]:
        with store.edit(self.RULE_MODULE):
            rule = self._find(self.RULE_MODULE, rule_id)
            if rule is None:
                return {"ok": False, "message": f"规则 {rule_id} 不存在"}
            if rule["status"] != "草稿":
                return {"ok": False, "message": f"规则当前为「{rule['status']}」，不能提交确认"}
            rule["status"] = "待确认"
            rule["pending"] = True
            return {"ok": True, "message": "阈值规则已提交，等待田块登记确认", "entry": rule}

    def confirm_threshold(self, rule_id: int) -> dict[str, Any]:
        with store.edit(self.RULE_MODULE):
            rule = self._find(self.RULE_MODULE, rule_id)
            if rule is None:
                return {"ok": False, "message": f"规则 {rule_id} 不存在"}
            if rule["status"] != "待确认":
                return {"ok": False, "message": f"规则当前为「{rule['status']}」，不能确认"}
            rule["status"] = "已确认"
            rule["pending"] = False
            rule["确认时间"] = _now()
            return {"ok": True, "message": f"{rule['地段名称']} 积水上限 {rule['积水上限厘米']} 厘米已生效", "entry": rule}

    # ---------- 田块端：复灌核定单 ----------

    def issue_form(self, field_code: str, segment: str, measured_cm: float,
                   technician: str = "", remark: str = "") -> dict[str, Any]:
        """农技员按实际测量出具复灌核定单；阈值按田块登记的核定规则执行。"""
        with store.edit(self.FORM_MODULE):
            rule = self._active_rule(field_code, segment)
            if rule is None or rule.get("status") != "已确认":
                return {"ok": False, "message": f"{field_code} {segment} 尚无已确认的积水上限规则，无法出具核定单"}
            if measured_cm < 0:
                return {"ok": False, "message": "实测积水不能为负数"}
            limit = float(rule["积水上限厘米"])
            # 积水上限校验：实测达到上限即不满足复灌条件，必须低于阈值。
            verdict = "符合复灌" if measured_cm < limit else "不符合复灌"
            rows = store.rows(self.FORM_MODULE)
            docket_no = _next_doc(FORM_PREFIX, self.FORM_MODULE, "单据编号")
            entry = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "单据编号": docket_no,
                "单据类型": "复灌核定单",
                "田块编号": field_code,
                "地段名称": segment,
                "实测积水厘米": measured_cm,
                "阈值上限厘米": limit,
                "阈值判定": verdict,
                "原联编号": docket_no,
                "关联更正单": "",
                "负责人": technician,
                "登记编号": docket_no,
                "生效版本": "v1",
                "备注说明": remark,
                "status": "草稿",
                "pending": True,
                "abnormal": measured_cm >= limit,
            }
            rows.append(entry)
            return {
                "ok": True,
                "message": f"{segment} 核定单 {docket_no} 已出具（实测 {measured_cm} / 上限 {limit} 厘米，{verdict}）",
                "entry": entry,
            }

    def submit_form(self, form_id: int) -> dict[str, Any]:
        with store.edit(self.FORM_MODULE):
            form = self._find(self.FORM_MODULE, form_id)
            if form is None or form.get("单据类型") != "复灌核定单":
                return {"ok": False, "message": f"核定单 {form_id} 不存在"}
            if form["status"] != "草稿":
                return {"ok": False, "message": f"核定单当前为「{form['status']}」，不能提交"}
            form["status"] = "待确认"
            form["pending"] = True
            return {"ok": True, "message": f"核定单 {form['单据编号']} 已提交确认", "entry": form}

    def confirm_form(self, form_id: int) -> dict[str, Any]:
        with store.edit(self.FORM_MODULE):
            form = self._find(self.FORM_MODULE, form_id)
            if form is None or form.get("单据类型") != "复灌核定单":
                return {"ok": False, "message": f"核定单 {form_id} 不存在"}
            if form["status"] != "待确认":
                return {"ok": False, "message": f"核定单当前为「{form['status']}」，不能确认"}
            form["status"] = "已确认"
            form["pending"] = False
            form["确认时间"] = _now()
            return {"ok": True, "message": f"核定单 {form['单据编号']} 已确认，灌溉端可接收对账", "entry": form}

    # ---------- 田块端：更正单 ----------

    def submit_correction(self, original_docket_no: str, new_measured_cm: float,
                          technician: str = "", reason: str = "") -> dict[str, Any]:
        """农技员补报实测并提交更正；田块端收到提交答复，灌溉端状态不随之变化。"""
        with store.edit(self.FORM_MODULE):
            original = self._form_by_docket(original_docket_no)
            if original is None:
                return {"ok": False, "message": f"原联 {original_docket_no} 不存在"}
            if original["status"] == "已作废":
                return {"ok": False, "message": f"原联 {original_docket_no} 已作废，不能再提更正"}
            if new_measured_cm < 0:
                return {"ok": False, "message": "更正实测不能为负数"}
            limit = float(original["阈值上限厘米"])
            verdict = "符合复灌" if new_measured_cm < limit else "不符合复灌"
            rows = store.rows(self.FORM_MODULE)
            correction_no = _next_doc(CORRECT_PREFIX, self.FORM_MODULE, "单据编号")
            entry = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "单据编号": correction_no,
                "单据类型": "更正单",
                "田块编号": original["田块编号"],
                "地段名称": original["地段名称"],
                "实测积水厘米": new_measured_cm,
                "阈值上限厘米": limit,
                "阈值判定": verdict,
                "原联编号": original_docket_no,
                "关联更正单": correction_no,
                "负责人": technician,
                "登记编号": correction_no,
                "生效版本": "v2",
                "备注说明": reason,
                "status": "待更正",
                "pending": True,
                "abnormal": new_measured_cm >= limit,
                "更正原实测": original["实测积水厘米"],
                "提交时间": _now(),
            }
            rows.append(entry)
            # 提交答复只落在田块端：原联进入待核，灌溉端尚未收到核定状态更新。
            original["status"] = "待更正"
            original["pending"] = True
            original["关联更正单"] = correction_no
            return {
                "ok": True,
                "message": f"更正单 {correction_no} 已提交（{original_docket_no} 实测改为 {new_measured_cm} 厘米），待田块登记确认",
                "entry": entry,
            }

    def confirm_correction(self, correction_id: int) -> dict[str, Any]:
        """田块登记确认更正：原联立即作废；同步联若已到灌溉端则置待核/失效。"""
        with store.edit(self.FORM_MODULE):
            correction = self._find(self.FORM_MODULE, correction_id)
            if correction is None or correction.get("单据类型") != "更正单":
                return {"ok": False, "message": f"更正单 {correction_id} 不存在"}
            if correction["status"] != "待更正":
                return {"ok": False, "message": f"更正单当前为「{correction['status']}」，不能确认"}
            original = self._form_by_docket(correction["原联编号"])
            if original is None:
                return {"ok": False, "message": "更正单关联的原联不存在"}
            correction["status"] = "已确认"
            correction["pending"] = False
            correction["确认时间"] = _now()
            # 9 厘米的更正一旦确认，原联不能再新增实放。
            original["status"] = "已作废"
            original["pending"] = False
            original["abnormal"] = True
            original["作废原因"] = (
                f"更正单 {correction['单据编号']} 确认：实测由 {correction.get('更正原实测')} "
                f"厘米改为 {correction['实测积水厘米']} 厘米，判定{correction['阈值判定']}"
            )
            original["作废时间"] = _now()

        # 同步联属于灌溉端模块，单独开事务留痕。
        with store.edit(self.SYNC_MODULE):
            sync_row = self._sync_by_docket(original["单据编号"])
            if sync_row is not None and sync_row["status"] != "已实放":
                old_status = sync_row["status"]
                sync_row["status"] = "已失效" if correction["阈值判定"] == "不符合复灌" else "待核"
                sync_row["pending"] = True
                sync_row["abnormal"] = True
                sync_row["待核原因"] = (
                    f"田块端更正单 {correction['单据编号']} 已确认（{old_status} → {sync_row['status']}），"
                    "原联不得再新增实放"
                )
                sync_row["失效时间"] = _now()
        return {
            "ok": True,
            "message": f"更正单 {correction['单据编号']} 已确认，原联 {original['单据编号']} 作废，不得再新增实放",
            "entry": correction,
        }

    def list_forms(self, field_code: str = "", segment: str = "") -> list[dict[str, Any]]:
        rows = store.rows(self.FORM_MODULE)
        return [
            r for r in rows
            if (not field_code or r.get("田块编号") == field_code)
            and (not segment or r.get("地段名称") == segment)
        ]

    # ---------- 灌溉端：核定同步联（含同步延迟） ----------

    def sync_form(self, docket_no: str) -> dict[str, Any]:
        """灌溉端接收田块端已确认核定单，生成自己的原联镜像。"""
        with store.edit(self.SYNC_MODULE):
            form = self._form_by_docket(docket_no)
            if form is None:
                return {"ok": False, "message": f"核定单 {docket_no} 不存在"}
            if form["status"] != "已确认":
                return {"ok": False, "message": f"核定单当前为「{form['status']}」，只有已确认核定单才能同步到灌溉端"}
            if self._sync_by_docket(docket_no) is not None:
                return {"ok": False, "message": f"核定单 {docket_no} 已在灌溉端登记过原联"}
            rows = store.rows(self.SYNC_MODULE)
            yuanlian_no = _next_doc(SYNC_PREFIX, self.SYNC_MODULE, "原联编号")
            entry = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "原联编号": yuanlian_no,
                "田块编号": form["田块编号"],
                "地段名称": form["地段名称"],
                "实测积水厘米": form["实测积水厘米"],
                "阈值上限厘米": form["阈值上限厘米"],
                "核定单编号": docket_no,
                "同步版本": form.get("生效版本", "v1"),
                "负责人": "",
                "登记编号": yuanlian_no,
                "生效版本": form.get("生效版本", "v1"),
                "备注说明": "",
                "status": "待同步",
                "pending": True,
                "abnormal": False,
            }
            rows.append(entry)
            return {"ok": True, "message": f"灌溉端已接收核定单 {docket_no}，原联 {yuanlian_no} 待确认接收", "entry": entry}

    def confirm_sync(self, sync_id: int) -> dict[str, Any]:
        with store.edit(self.SYNC_MODULE):
            sync_row = self._find(self.SYNC_MODULE, sync_id)
            if sync_row is None:
                return {"ok": False, "message": f"同步联 {sync_id} 不存在"}
            if sync_row["status"] != "待同步":
                return {"ok": False, "message": f"同步联当前为「{sync_row['status']}」，不能确认接收"}
            sync_row["status"] = "已同步"
            sync_row["pending"] = False
            sync_row["接收时间"] = _now()
            return {"ok": True, "message": f"原联 {sync_row['原联编号']} 已同步，管水员可据此发起开闸", "entry": sync_row}

    # ---------- 两侧对照 ----------

    def compare_status(self, yuanlian_no: str) -> dict[str, Any]:
        """两处对照：更正是否确认、原联是否仍能办理，并给出待核/不能使用的原因。"""
        sync_row = self._sync_by_yuanlian(yuanlian_no)
        if sync_row is None:
            return {"ok": False, "message": f"灌溉端原联 {yuanlian_no} 不存在"}
        form = self._form_by_docket(sync_row["核定单编号"])
        field_status = form["status"] if form else "核定单缺失"
        irrigation_status = sync_row["status"]
        correction_no = form.get("关联更正单", "") if form else ""
        correction = next(
            (r for r in store.rows(self.FORM_MODULE)
             if r.get("单据类型") == "更正单" and r.get("单据编号") == correction_no),
            None,
        )

        # 田块端口径：原联只要未作废就仍在田块端可办理。
        field_usable = field_status not in ("已作废", "核定单缺失")
        # 灌溉端口径：已同步且未实放/失效/待核才可新增开闸。
        irrigation_usable = irrigation_status in ("已同步",)

        measured = float(sync_row["实测积水厘米"])
        limit = float(sync_row["阈值上限厘米"])
        under_limit = measured < limit

        reasons: list[str] = []
        if field_status == "待更正":
            reasons.append(
                f"田块端已收到更正单 {correction_no} 的提交答复（待确认），原联 {yuanlian_no} 处于待核；"
                "灌溉端尚未收到核定状态更新，暂按原联实测办理"
            )
        if field_status == "已作废":
            reasons.append(
                f"田块端更正单 {correction_no} 已确认，原联 {yuanlian_no} 已作废，不能再新增实放"
            )
        if irrigation_status == "待核":
            reasons.append(sync_row.get("待核原因", "灌溉端原联待核"))
        if irrigation_status == "已失效":
            reasons.append(sync_row.get("待核原因", "灌溉端原联已失效"))
        if not under_limit:
            reasons.append(f"实测 {measured} 厘米已达到/超过上限 {limit} 厘米，积水上限校验不通过")
        if irrigation_status == "已实放":
            reasons.append("该原联已登记实放，不能重复开闸")
        if not reasons:
            reasons.append("两侧核定一致，原联有效，可凭联办理开闸")

        can_open = field_usable and irrigation_usable and under_limit
        return {
            "ok": True,
            "原联编号": yuanlian_no,
            "田块编号": sync_row["田块编号"],
            "地段名称": sync_row["地段名称"],
            "核定单编号": sync_row["核定单编号"],
            "实测积水厘米": measured,
            "阈值上限厘米": limit,
            "田块端状态": field_status,
            "田块端原联可用": field_usable,
            "灌溉端状态": irrigation_status,
            "灌溉端原联可用": irrigation_usable,
            "更正单编号": correction_no,
            "更正单状态": correction["status"] if correction else "无更正",
            "更正是否已确认": bool(correction and correction["status"] == "已确认"),
            "是否可开闸": can_open,
            "对照结论": "原联可办理" if can_open else "原联待核或不可使用",
            "原因说明": reasons,
        }

    # ---------- 灌溉端：开闸与放水回执（幂等） ----------

    def _eligible_for_gate(self, yuanlian_no: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """开闸前的两侧对照校验，返回同步联与对照结论。"""
        comparison = self.compare_status(yuanlian_no)
        if not comparison.get("ok"):
            return None, comparison
        if not comparison["是否可开闸"]:
            comparison["ok"] = False
            comparison["message"] = "；".join(comparison["原因说明"])
            return None, comparison
        return self._sync_by_yuanlian(yuanlian_no), comparison

    def open_gate(self, yuanlian_no: str, volume_fang: float, idempotency_key: str,
                  keeper: str = "") -> dict[str, Any]:
        """管水员凭复灌核定单原联登记开闸；同幂等键重试只返回首次结果，实放只记一次。"""
        if volume_fang <= 0:
            return {"ok": False, "message": "实放水量必须为正数"}

        # 幂等：同次开闸请求（同一幂等键）重试，直接回放首次结果。
        existing = next(
            (r for r in store.rows(self.GATE_MODULE) if r.get("幂等键") == idempotency_key),
            None,
        )
        if existing is not None:
            receipt = next(
                (r for r in store.rows(self.RECEIPT_MODULE) if r.get("开闸单号") == existing["开闸单号"]),
                None,
            )
            return {
                "ok": True,
                "idempotent_replay": True,
                "message": f"开闸请求 {idempotency_key} 已办理过，按同次请求重试，不重复登记实放",
                "entry": existing,
                "receipt": receipt,
            }

        sync_row, comparison = self._eligible_for_gate(yuanlian_no)
        if sync_row is None:
            return comparison

        with store.edit(self.GATE_MODULE):
            gate_rows = store.rows(self.GATE_MODULE)
            gate_no = _next_doc(GATE_PREFIX, self.GATE_MODULE, "开闸单号")
            opened_at = _now()
            gate_entry = {
                "id": max((int(r.get("id", 0)) for r in gate_rows), default=0) + 1,
                "开闸单号": gate_no,
                "田块编号": sync_row["田块编号"],
                "地段名称": sync_row["地段名称"],
                "关联原联": yuanlian_no,
                "核定单编号": sync_row["核定单编号"],
                # 回执关联该地段的测值：沿用原联出具时的实测与阈值快照。
                "实测积水厘米": sync_row["实测积水厘米"],
                "阈值上限厘米": sync_row["阈值上限厘米"],
                "申请水量方": volume_fang,
                "幂等键": idempotency_key,
                "开闸时间": opened_at,
                "放水回执号": "",
                "负责人": keeper,
                "登记编号": gate_no,
                "生效版本": sync_row.get("生效版本", "v1"),
                "备注说明": "",
                "status": "已开闸",
                "pending": False,
                "abnormal": False,
            }
            gate_rows.append(gate_entry)

            with store.edit(self.RECEIPT_MODULE):
                receipt_rows = store.rows(self.RECEIPT_MODULE)
                receipt_no = _next_doc(RECEIPT_PREFIX, self.RECEIPT_MODULE, "回执编号")
                receipt = {
                    "id": max((int(r.get("id", 0)) for r in receipt_rows), default=0) + 1,
                    "回执编号": receipt_no,
                    "开闸单号": gate_no,
                    "田块编号": sync_row["田块编号"],
                    "地段名称": sync_row["地段名称"],
                    "关联原联": yuanlian_no,
                    "核定单编号": sync_row["核定单编号"],
                    # 历史回执保留开闸当时的实测和阈值，事后更正不回改。
                    "实测积水厘米": sync_row["实测积水厘米"],
                    "阈值上限厘米": sync_row["阈值上限厘米"],
                    "实放水量方": volume_fang,
                    "办理时间": opened_at,
                    "负责人": keeper,
                    "登记编号": receipt_no,
                    "生效版本": sync_row.get("生效版本", "v1"),
                    "备注说明": "放水回执留存开闸当时测值与阈值快照",
                    "status": "已留存",
                    "pending": False,
                    "abnormal": False,
                }
                receipt_rows.append(receipt)

            gate_entry["放水回执号"] = receipt_no

        with store.edit(self.SYNC_MODULE):
            sync_row = self._sync_by_yuanlian(yuanlian_no)
            if sync_row is not None and sync_row["status"] != "已实放":
                sync_row["status"] = "已实放"
                sync_row["pending"] = False
                sync_row["实放开闸单号"] = gate_no
                sync_row["实放时间"] = opened_at

        return {
            "ok": True,
            "idempotent_replay": False,
            "message": f"原联 {yuanlian_no} 开闸成功，实放 {volume_fang} 方，回执 {receipt_no}",
            "entry": gate_entry,
            "receipt": receipt,
            "comparison": comparison,
        }

    def retry_gate(self, idempotency_key: str) -> dict[str, Any]:
        """中断答复后用同次开闸请求重试：有则回放，没有则提示无法重试。"""
        existing = next(
            (r for r in store.rows(self.GATE_MODULE) if r.get("幂等键") == idempotency_key),
            None,
        )
        if existing is None:
            return {"ok": False, "message": f"幂等键 {idempotency_key} 没有对应开闸请求，无法重试"}
        receipt = next(
            (r for r in store.rows(self.RECEIPT_MODULE) if r.get("开闸单号") == existing["开闸单号"]),
            None,
        )
        return {
            "ok": True,
            "idempotent_replay": True,
            "message": "同次开闸请求重试命中首次办理结果，实放仅记一次",
            "entry": existing,
            "receipt": receipt,
        }

    def segment_released(self, field_code: str, segment: str) -> bool:
        """该地段是否已存在留存的放水回执。"""
        return any(
            r.get("田块编号") == field_code and r.get("地段名称") == segment
            for r in store.rows(self.RECEIPT_MODULE)
        )


# 单例领域服务，路由层统一通过它办理业务。
reirrigate_domain = ReirrigateDomain()
