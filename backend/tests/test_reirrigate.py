"""低洼田积水复灌领域端到端测试。

完整复现题述剧本：
1. 农技员为同一田块甲段、乙段分别录入 8 厘米积水上限；
2. 甲段实测 7 厘米出具核定单 → 同步 → 开闸实放 6 方，回执留存测值/阈值快照；
3. 乙段实测 7 厘米取得原联、尚未开闸；补报 9 厘米更正并提交（田块端已收答复、
   灌溉端未收状态更新），管水员继续凭原联可办理，两处对照能说明「待核」原因；
4. 更正确认后原联作废，不能再新增实放；
5. 乙段补测 7 厘米确认后按新核定才可登记实放；
6. 中断答复后同次开闸请求重试，实放只记一次；
7. 甲段已放 6 方的历史回执保持开闸当时的实测与阈值不变。
"""
from __future__ import annotations

import os
import tempfile
import unittest


class ReirrigateStoryTest(unittest.TestCase):
    def setUp(self) -> None:
        # 每个用例使用独立临时库，避免示例数据与用例互相污染。
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["WORKBENCH_DB"] = os.path.join(self.tmp.name, "reirr-test.sqlite3")
        # 确保 store 单例在设置环境变量后才构建。
        import importlib
        import app.store as store_mod
        importlib.reload(store_mod)
        import app.services.reirrigate as reirr_mod
        importlib.reload(reirr_mod)
        self.store = store_mod.store
        self.domain = reirr_mod.reirrigate_domain
        self.field = "FIEL-0801"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # ---- 辅助 ----

    def _make_rule(self, segment: str, limit: float = 8.0) -> int:
        r = self.domain.set_threshold(self.field, segment, limit, technician="农技员小钱")
        self.assertTrue(r["ok"], r)
        rule_id = r["entry"]["id"]
        self.assertTrue(self.domain.submit_threshold(rule_id)["ok"])
        self.assertTrue(self.domain.confirm_threshold(rule_id)["ok"])
        return rule_id

    def _issue_confirmed_form(self, segment: str, measured: float) -> str:
        r = self.domain.issue_form(self.field, segment, measured, technician="农技员小钱")
        self.assertTrue(r["ok"], r)
        form_id = r["entry"]["id"]
        self.assertTrue(self.domain.submit_form(form_id)["ok"])
        self.assertTrue(self.domain.confirm_form(form_id)["ok"])
        return r["entry"]["单据编号"]

    def _sync_confirmed(self, docket_no: str) -> tuple[str, int]:
        r = self.domain.sync_form(docket_no)
        self.assertTrue(r["ok"], r)
        sync_id = r["entry"]["id"]
        yuanlian = r["entry"]["原联编号"]
        self.assertTrue(self.domain.confirm_sync(sync_id)["ok"])
        return yuanlian, sync_id

    # ---- 用例 ----

    def test_threshold_two_segments_and_upper_limit_validation(self):
        """两段各自录入阈值；实测达到上限的核定单判定为不符合复灌。"""
        self._make_rule("甲段", 8.0)
        self._make_rule("乙段", 8.0)
        # 同一地段不能重复录入。
        dup = self.domain.set_threshold(self.field, "甲段", 9.0)
        self.assertFalse(dup["ok"])

        ok_form = self.domain.issue_form(self.field, "甲段", 7.0)
        self.assertTrue(ok_form["ok"])
        self.assertEqual(ok_form["entry"]["阈值判定"], "符合复灌")
        self.assertEqual(ok_form["entry"]["阈值上限厘米"], 8.0)

        bad_form = self.domain.issue_form(self.field, "乙段", 8.0)
        self.assertTrue(bad_form["ok"])
        self.assertEqual(bad_form["entry"]["阈值判定"], "不符合复灌")
        self.assertTrue(bad_form["entry"]["abnormal"])

        # 没有已确认规则不能出单。
        no_rule = self.domain.issue_form("FIEL-OTHER", "甲段", 5.0)
        self.assertFalse(no_rule["ok"])

    def test_segment_a_release_and_receipt_snapshot(self):
        """甲段：7 厘米 → 核定 → 原联 → 开闸实放 6 方，回执留存当时测值与阈值。"""
        self._make_rule("甲段")
        docket_a = self._issue_confirmed_form("甲段", 7.0)
        yuanlian_a, _ = self._sync_confirmed(docket_a)

        opened = self.domain.open_gate(yuanlian_a, 6.0, "REQ-A-1", keeper="管水员老周")
        self.assertTrue(opened["ok"], opened)
        self.assertFalse(opened["idempotent_replay"])
        receipt = opened["receipt"]
        self.assertEqual(receipt["实放水量方"], 6.0)
        self.assertEqual(receipt["实测积水厘米"], 7.0)
        self.assertEqual(receipt["阈值上限厘米"], 8.0)
        self.assertTrue(receipt["办理时间"])
        self.assertEqual(receipt["关联原联"], yuanlian_a)

        # 已实放原联不能再开闸。
        again = self.domain.open_gate(yuanlian_a, 3.0, "REQ-A-2")
        self.assertFalse(again["ok"])
        self.assertIn("已登记实放", again["message"])

    def test_segment_b_correction_pending_then_confirmed_blocks_original(self):
        """乙段：更正提交后两侧状态分裂可对照；确认后原联失效不能新增实放。"""
        self._make_rule("乙段")
        docket_b = self._issue_confirmed_form("乙段", 7.0)
        yuanlian_b, _ = self._sync_confirmed(docket_b)

        # 农技员补报 9 厘米并提交更正：田块端收到答复，灌溉端尚未更新。
        corr = self.domain.submit_correction(docket_b, 9.0, technician="农技员小钱",
                                             reason="补测发现积水上涨")
        self.assertTrue(corr["ok"], corr)
        correction_id = corr["entry"]["id"]
        correction_no = corr["entry"]["单据编号"]

        compare_pending = self.domain.compare_status(yuanlian_b)
        self.assertTrue(compare_pending["ok"])
        self.assertEqual(compare_pending["田块端状态"], "待更正")
        self.assertEqual(compare_pending["灌溉端状态"], "已同步")  # 灌溉端还没收到核定状态更新
        self.assertFalse(compare_pending["更正是否已确认"])
        self.assertTrue(compare_pending["是否可开闸"], compare_pending)
        self.assertTrue(any("待核" in reason for reason in compare_pending["原因说明"]))

        # 管水员继续用乙段原联发起开闸：同步延迟期间按原联实测仍可办理（本用例先不真正开闸）。
        # 这里验证校验函数放行；真正开闸放到更正确认后的拦截用例之外。
        eligible, comparison = self.domain._eligible_for_gate(yuanlian_b)
        self.assertIsNotNone(eligible)
        self.assertTrue(comparison["是否可开闸"])

        # 田块登记确认 9 厘米更正。
        confirmed = self.domain.confirm_correction(correction_id)
        self.assertTrue(confirmed["ok"], confirmed)

        compare_done = self.domain.compare_status(yuanlian_b)
        self.assertTrue(compare_done["更正是否已确认"])
        self.assertEqual(compare_done["田块端状态"], "已作废")
        self.assertEqual(compare_done["灌溉端状态"], "已失效")
        self.assertFalse(compare_done["田块端原联可用"])
        self.assertFalse(compare_done["灌溉端原联可用"])
        self.assertFalse(compare_done["是否可开闸"])
        self.assertTrue(any("不能再新增实放" in reason for reason in compare_done["原因说明"]))

        # 原联不能再新增实放。
        blocked = self.domain.open_gate(yuanlian_b, 5.0, "REQ-B-BLOCKED")
        self.assertFalse(blocked["ok"])
        self.assertIn("不能再新增实放", blocked["message"])
        # 没有产生任何回执。
        self.assertEqual(len(self.store.rows("irrreceipt")), 0)

    def test_remeasure_after_correction_then_new_form_can_release(self):
        """乙段补测 7 厘米并确认，按新核定才可登记实放。"""
        self._make_rule("乙段")
        old_docket = self._issue_confirmed_form("乙段", 7.0)
        old_yuanlian, _ = self._sync_confirmed(old_docket)
        corr = self.domain.submit_correction(old_docket, 9.0)
        self.assertTrue(self.domain.confirm_correction(corr["entry"]["id"])["ok"])
        self.assertFalse(self.domain.open_gate(old_yuanlian, 4.0, "REQ-OLD")["ok"])

        # 重新实测 7 厘米，出具新核定单并走完整链路。
        new_docket = self._issue_confirmed_form("乙段", 7.0)
        self.assertNotEqual(new_docket, old_docket)
        new_yuanlian, _ = self._sync_confirmed(new_docket)
        opened = self.domain.open_gate(new_yuanlian, 4.0, "REQ-NEW-1")
        self.assertTrue(opened["ok"], opened)
        self.assertEqual(opened["receipt"]["实放水量方"], 4.0)
        self.assertEqual(opened["receipt"]["实测积水厘米"], 7.0)

    def test_gate_retry_is_idempotent_single_release(self):
        """中断答复后用同次开闸请求重试：实放只记一次。"""
        self._make_rule("甲段")
        docket = self._issue_confirmed_form("甲段", 7.0)
        yuanlian, _ = self._sync_confirmed(docket)

        first = self.domain.open_gate(yuanlian, 6.0, "REQ-IDEM-1")
        self.assertTrue(first["ok"])
        first_gate_no = first["entry"]["开闸单号"]
        first_receipt_no = first["receipt"]["回执编号"]

        # 模拟答复中断：客户端用同一幂等键重试。
        retry = self.domain.open_gate(yuanlian, 6.0, "REQ-IDEM-1")
        self.assertTrue(retry["ok"])
        self.assertTrue(retry["idempotent_replay"])
        self.assertEqual(retry["entry"]["开闸单号"], first_gate_no)
        self.assertEqual(retry["receipt"]["回执编号"], first_receipt_no)

        # 显式重试接口同样回放。
        retry2 = self.domain.retry_gate("REQ-IDEM-1")
        self.assertTrue(retry2["ok"])
        self.assertTrue(retry2["idempotent_replay"])

        receipts = self.store.rows("irrreceipt")
        gates = self.store.rows("irrgate")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(len(gates), 1)
        self.assertEqual(receipts[0]["实放水量方"], 6.0)

        # 未知幂等键不能重试。
        self.assertFalse(self.domain.retry_gate("REQ-UNKNOWN")["ok"])

    def test_historical_receipt_kept_after_later_correction(self):
        """甲段已放 6 方的回执不受后续任何更正影响，保留开闸当时测值与阈值。"""
        self._make_rule("甲段")
        docket_a = self._issue_confirmed_form("甲段", 7.0)
        yuanlian_a, _ = self._sync_confirmed(docket_a)
        opened = self.domain.open_gate(yuanlian_a, 6.0, "REQ-A-HIST")
        self.assertTrue(opened["ok"])

        # 即便田块端事后再提更正，已实放原联与回执保持原样。
        corr = self.domain.submit_correction(docket_a, 9.0)
        self.assertTrue(corr["ok"])
        # 已实放的同步联在确认更正时不应被改写为失效（历史实放凭据留存）。
        self.assertTrue(self.domain.confirm_correction(corr["entry"]["id"])["ok"])

        receipt = self.store.rows("irrreceipt")[0]
        self.assertEqual(receipt["实放水量方"], 6.0)
        self.assertEqual(receipt["实测积水厘米"], 7.0)
        self.assertEqual(receipt["阈值上限厘米"], 8.0)
        sync_row = self.domain._sync_by_yuanlian(yuanlian_a)
        self.assertEqual(sync_row["status"], "已实放")

    def test_full_story_end_to_end(self):
        """题述完整剧本串联：甲乙两段全部关键节点。"""
        # 阈值两段录入。
        self._make_rule("甲段", 8.0)
        self._make_rule("乙段", 8.0)

        # 甲段：7 厘米，实放 6 方。
        docket_a = self._issue_confirmed_form("甲段", 7.0)
        yl_a, _ = self._sync_confirmed(docket_a)
        gate_a = self.domain.open_gate(yl_a, 6.0, "STORY-A")
        self.assertTrue(gate_a["ok"])

        # 乙段：7 厘米取得原联，尚未开闸。
        docket_b = self._issue_confirmed_form("乙段", 7.0)
        yl_b, _ = self._sync_confirmed(docket_b)
        self.assertEqual(self.domain.compare_status(yl_b)["灌溉端状态"], "已同步")

        # 补报 9 厘米更正并提交（田块端有答复，灌溉端无更新）。
        corr = self.domain.submit_correction(docket_b, 9.0)
        self.assertTrue(corr["ok"])
        mid = self.domain.compare_status(yl_b)
        self.assertEqual(mid["田块端状态"], "待更正")
        self.assertEqual(mid["灌溉端状态"], "已同步")
        self.assertTrue(mid["是否可开闸"])  # 继续用原联仍可办理

        # 确认更正 → 原联不能再新增实放。
        self.assertTrue(self.domain.confirm_correction(corr["entry"]["id"])["ok"])
        self.assertFalse(self.domain.open_gate(yl_b, 5.0, "STORY-B-OLD")["ok"])

        # 乙段补测 7 厘米确认后按新核定登记实放。
        docket_b2 = self._issue_confirmed_form("乙段", 7.0)
        yl_b2, _ = self._sync_confirmed(docket_b2)
        gate_b = self.domain.open_gate(yl_b2, 5.0, "STORY-B-NEW")
        self.assertTrue(gate_b["ok"])
        # 同次请求重试只记一次。
        replay = self.domain.open_gate(yl_b2, 5.0, "STORY-B-NEW")
        self.assertTrue(replay["idempotent_replay"])

        # 总回执：甲段 6 方一条、乙段 5 方一条。
        receipts = self.store.rows("irrreceipt")
        self.assertEqual(len(receipts), 2)
        by_segment = {r["地段名称"]: r for r in receipts}
        self.assertEqual(by_segment["甲段"]["实放水量方"], 6.0)
        self.assertEqual(by_segment["甲段"]["实测积水厘米"], 7.0)
        self.assertEqual(by_segment["乙段"]["实放水量方"], 5.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
