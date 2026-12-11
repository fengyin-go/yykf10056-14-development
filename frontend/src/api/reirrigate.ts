import { request } from './client'

/** 低洼田积水复灌链路 API：田块登记端与灌溉安排端。 */

export type ApiResult<T = Record<string, unknown>> = {
  ok: boolean
  message?: string
  idempotent_replay?: boolean
  entry?: T
  receipt?: T
  comparison?: CompareResult
  [field: string]: unknown
}

export type CompareResult = {
  ok: boolean
  原联编号: string
  田块编号: string
  地段名称: string
  核定单编号: string
  实测积水厘米: number
  阈值上限厘米: number
  田块端状态: string
  田块端原联可用: boolean
  灌溉端状态: string
  灌溉端原联可用: boolean
  更正单编号: string
  更正单状态: string
  更正是否已确认: boolean
  是否可开闸: boolean
  对照结论: string
  原因说明: string[]
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<ApiResult<T>> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) throw new Error(`接口返回 ${response.status}，业务未受理`)
  return (await response.json()) as ApiResult<T>
}

// ---- 田块端：积水上限规则 ----

export function setThreshold(fieldCode: string, segment: string, limitCm: number, technician = '') {
  return postJson('/api/reirrigate/thresholds', {
    田块编号: fieldCode,
    地段名称: segment,
    积水上限厘米: limitCm,
    负责人: technician,
  })
}

export function submitThreshold(ruleId: number) {
  return postJson(`/api/reirrigate/thresholds/${ruleId}/submit`, {})
}

export function confirmThreshold(ruleId: number) {
  return postJson(`/api/reirrigate/thresholds/${ruleId}/confirm`, {})
}

// ---- 田块端：复灌核定单 ----

export function issueForm(fieldCode: string, segment: string, measuredCm: number, technician = '') {
  return postJson('/api/reirrigate/forms', {
    田块编号: fieldCode,
    地段名称: segment,
    实测积水厘米: measuredCm,
    负责人: technician,
  })
}

export function submitForm(formId: number) {
  return postJson(`/api/reirrigate/forms/${formId}/submit`, {})
}

export function confirmForm(formId: number) {
  return postJson(`/api/reirrigate/forms/${formId}/confirm`, {})
}

// ---- 田块端：更正单 ----

export function submitCorrection(originalDocketNo: string, newMeasuredCm: number, reason = '') {
  return postJson('/api/reirrigate/corrections', {
    原联编号: originalDocketNo,
    实测积水厘米: newMeasuredCm,
    更正原因: reason,
  })
}

export function confirmCorrection(correctionId: number) {
  return postJson(`/api/reirrigate/corrections/${correctionId}/confirm`, {})
}

// ---- 灌溉端：核定同步 ----

export function syncForm(docketNo: string) {
  return postJson('/api/reirrigate/sync', { 核定单编号: docketNo })
}

export function confirmSync(syncId: number) {
  return postJson(`/api/reirrigate/sync/${syncId}/confirm`, {})
}

// ---- 两侧对照 ----

export async function compareStatus(yuanlianNo: string): Promise<CompareResult> {
  const response = await request(`/api/reirrigate/compare/${encodeURIComponent(yuanlianNo)}`)
  if (!response.ok) throw new Error(`接口返回 ${response.status}，对照失败`)
  return (await response.json()) as CompareResult
}

// ---- 灌溉端：开闸与放水回执（幂等） ----

export function openGate(yuanlianNo: string, volumeFang: number, idempotencyKey: string, keeper = '') {
  return postJson('/api/reirrigate/gates', {
    原联编号: yuanlianNo,
    实放水量方: volumeFang,
    幂等键: idempotencyKey,
    管水员: keeper,
  })
}

export function retryGate(idempotencyKey: string) {
  return postJson('/api/reirrigate/gates/retry', { 幂等键: idempotencyKey })
}
