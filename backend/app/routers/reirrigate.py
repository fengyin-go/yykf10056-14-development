"""低洼田积水复灌路由：田块端（阈值/核定单/更正）与灌溉端（同步/对照/开闸/回执）。

路由层只做参数接收与结果回传，业务判断全部在 ``ReirrigateDomain``。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.reirrigate import reirrigate_domain as domain

router = APIRouter(prefix="/api/reirrigate", tags=["积水复灌"])


class ThresholdPayload(BaseModel):
    field_code: str = Field(alias="田块编号")
    segment: str = Field(alias="地段名称")
    limit_cm: float = Field(alias="积水上限厘米")
    technician: str = Field(default="", alias="负责人")

    model_config = {"populate_by_name": True}


class MeasurePayload(BaseModel):
    field_code: str = Field(alias="田块编号")
    segment: str = Field(alias="地段名称")
    measured_cm: float = Field(alias="实测积水厘米")
    technician: str = Field(default="", alias="负责人")
    remark: str = Field(default="", alias="备注说明")

    model_config = {"populate_by_name": True}


class CorrectionPayload(BaseModel):
    original_docket_no: str = Field(alias="原联编号")
    new_measured_cm: float = Field(alias="实测积水厘米")
    technician: str = Field(default="", alias="负责人")
    reason: str = Field(default="", alias="更正原因")

    model_config = {"populate_by_name": True}


class DocketPayload(BaseModel):
    docket_no: str = Field(alias="核定单编号")

    model_config = {"populate_by_name": True}


class GatePayload(BaseModel):
    yuanlian_no: str = Field(alias="原联编号")
    volume_fang: float = Field(alias="实放水量方")
    idempotency_key: str = Field(alias="幂等键")
    keeper: str = Field(default="", alias="管水员")

    model_config = {"populate_by_name": True}


class RetryPayload(BaseModel):
    idempotency_key: str = Field(alias="幂等键")

    model_config = {"populate_by_name": True}


def _wrap(result: dict[str, Any]) -> dict[str, Any]:
    return result


# ---------- 田块端：积水上限规则 ----------

@router.post("/thresholds")
def set_threshold(payload: ThresholdPayload):
    return _wrap(domain.set_threshold(
        payload.field_code, payload.segment, payload.limit_cm, payload.technician))


@router.post("/thresholds/{rule_id}/submit")
def submit_threshold(rule_id: int):
    return _wrap(domain.submit_threshold(rule_id))


@router.post("/thresholds/{rule_id}/confirm")
def confirm_threshold(rule_id: int):
    return _wrap(domain.confirm_threshold(rule_id))


# ---------- 田块端：复灌核定单 ----------

@router.post("/forms")
def issue_form(payload: MeasurePayload):
    return _wrap(domain.issue_form(
        payload.field_code, payload.segment, payload.measured_cm,
        payload.technician, payload.remark))


@router.post("/forms/{form_id}/submit")
def submit_form(form_id: int):
    return _wrap(domain.submit_form(form_id))


@router.post("/forms/{form_id}/confirm")
def confirm_form(form_id: int):
    return _wrap(domain.confirm_form(form_id))


# ---------- 田块端：更正单 ----------

@router.post("/corrections")
def submit_correction(payload: CorrectionPayload):
    return _wrap(domain.submit_correction(
        payload.original_docket_no, payload.new_measured_cm,
        payload.technician, payload.reason))


@router.post("/corrections/{correction_id}/confirm")
def confirm_correction(correction_id: int):
    return _wrap(domain.confirm_correction(correction_id))


# ---------- 灌溉端：核定同步 ----------

@router.post("/sync")
def sync_form(payload: DocketPayload):
    return _wrap(domain.sync_form(payload.docket_no))


@router.post("/sync/{sync_id}/confirm")
def confirm_sync(sync_id: int):
    return _wrap(domain.confirm_sync(sync_id))


# ---------- 两侧对照 ----------

@router.get("/compare/{yuanlian_no}")
def compare_status(yuanlian_no: str):
    return _wrap(domain.compare_status(yuanlian_no))


# ---------- 灌溉端：开闸与放水回执 ----------

@router.post("/gates")
def open_gate(payload: GatePayload):
    return _wrap(domain.open_gate(
        payload.yuanlian_no, payload.volume_fang,
        payload.idempotency_key, payload.keeper))


@router.post("/gates/retry")
def retry_gate(payload: RetryPayload):
    return _wrap(domain.retry_gate(payload.idempotency_key))
