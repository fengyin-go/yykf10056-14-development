<template>
  <section class="page reirr-page" data-module="reirrigate">
    <header class="page-head">
      <div>
        <h2>低洼田积水复灌</h2>
        <p class="page-desc">
          农技员按田块登记的积水上限规则与实测出具复灌核定单；管水员凭灌溉端原联在灌溉安排开闸，
          放水回执留存开闸当时的实测与阈值。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" @click="reload">刷新台账</button>
      </div>
    </header>

    <p v-if="message" class="notice" :class="messageOk ? 'ok' : 'err'" data-testid="notice">
      {{ message }}
    </p>

    <!-- ========== 田块登记端 ========== -->
    <h3 class="panel-title">田块登记端（农技员办理）</h3>
    <div class="panel-grid">
      <form class="card" @submit.prevent="onSetThreshold">
        <h4>① 录入积水上限阈值（按地段）</h4>
        <label><span>田块编号</span><input v-model="thresholdForm.田块编号" placeholder="FIEL-0801" required /></label>
        <label><span>地段名称</span><input v-model="thresholdForm.地段名称" placeholder="甲段 / 乙段" required /></label>
        <label><span>积水上限厘米</span><input v-model.number="thresholdForm.积水上限厘米" type="number" min="1" step="0.1" required /></label>
        <button class="btn primary" type="submit">录入阈值（草稿）</button>
      </form>

      <form class="card" @submit.prevent="onIssueForm">
        <h4>② 按实测出具复灌核定单</h4>
        <label><span>田块编号</span><input v-model="formForm.田块编号" required /></label>
        <label><span>地段名称</span><input v-model="formForm.地段名称" required /></label>
        <label><span>实测积水厘米</span><input v-model.number="formForm.实测积水厘米" type="number" min="0" step="0.1" required /></label>
        <button class="btn primary" type="submit">出具核定单（草稿）</button>
      </form>

      <form class="card" @submit.prevent="onSubmitCorrection">
        <h4>③ 补报实测并提交更正</h4>
        <label><span>原联/核定单编号</span><input v-model="correctionForm.原联编号" placeholder="FGD-0001" required /></label>
        <label><span>更正后实测厘米</span><input v-model.number="correctionForm.实测积水厘米" type="number" min="0" step="0.1" required /></label>
        <label><span>更正原因</span><input v-model="correctionForm.更正原因" placeholder="补测发现积水上涨" /></label>
        <button class="btn primary" type="submit">提交更正（待确认）</button>
      </form>
    </div>

    <h4 class="ledger-title">积水上限规则台账</h4>
    <div class="table-scroll"><table class="data-table">
      <thead><tr><th>规则编号</th><th>田块编号</th><th>地段</th><th>上限厘米</th><th>状态</th><th>办理</th></tr></thead>
      <tbody>
        <tr v-for="row in rules" :key="String(row.id)" :data-status="String(row.status)">
          <td>{{ row.规则编号 }}</td><td>{{ row.田块编号 }}</td><td>{{ row.地段名称 }}</td>
          <td>{{ row.积水上限厘米 }}</td><td>{{ row.status }}</td>
          <td class="row-actions">
            <button v-if="row.status === '草稿'" class="link" type="button" @click="onThresholdAction(row.id, 'submit')">提交确认</button>
            <button v-if="row.status === '待确认'" class="link" type="button" @click="onThresholdAction(row.id, 'confirm')">确认规则</button>
            <span v-else class="muted">—</span>
          </td>
        </tr>
      </tbody>
    </table></div>

    <h4 class="ledger-title">复灌核定单 / 更正单台账</h4>
    <div class="table-scroll"><table class="data-table">
      <thead><tr>
        <th>单据编号</th><th>类型</th><th>田块</th><th>地段</th><th>实测厘米</th><th>上限厘米</th>
        <th>阈值判定</th><th>原联</th><th>状态</th><th>办理</th>
      </tr></thead>
      <tbody>
        <tr v-for="row in forms" :key="String(row.id)" :data-status="String(row.status)">
          <td>{{ row.单据编号 }}</td><td>{{ row.单据类型 }}</td><td>{{ row.田块编号 }}</td><td>{{ row.地段名称 }}</td>
          <td>{{ row.实测积水厘米 }}</td><td>{{ row.阈值上限厘米 }}</td><td>{{ row.阈值判定 }}</td>
          <td>{{ row.原联编号 }}</td><td>{{ row.status }}</td>
          <td class="row-actions">
            <template v-if="row.单据类型 === '复灌核定单'">
              <button v-if="row.status === '草稿'" class="link" type="button" @click="onFormAction(row.id, 'submit')">提交确认</button>
              <button v-if="row.status === '待确认'" class="link" type="button" @click="onFormAction(row.id, 'confirm')">确认核定</button>
              <button v-if="row.status === '已确认'" class="link" type="button" @click="onSync(String(row.单据编号))">同步到灌溉端</button>
              <span v-else-if="['待更正', '已作废'].includes(String(row.status))" class="muted">{{ row.status }}</span>
            </template>
            <template v-else>
              <button v-if="row.status === '待更正'" class="link danger" type="button" @click="onConfirmCorrection(row.id)">确认更正</button>
              <span v-else class="muted">{{ row.status }}</span>
            </template>
          </td>
        </tr>
      </tbody>
    </table></div>

    <!-- ========== 灌溉安排端 ========== -->
    <h3 class="panel-title irrigation">灌溉安排端（管水员办理）</h3>
    <div class="panel-grid">
      <form class="card" @submit.prevent="onCompare">
        <h4>④ 两处对照：更正是否确认、原联能否办理</h4>
        <label><span>灌溉端原联编号</span><input v-model="compareForm.原联编号" placeholder="YL-0001" required /></label>
        <button class="btn primary" type="submit">对照田块端 / 灌溉端</button>
      </form>

      <form class="card" @submit.prevent="onOpenGate">
        <h4>⑤ 凭原联登记开闸（同次请求幂等）</h4>
        <label><span>原联编号</span><input v-model="gateForm.原联编号" required /></label>
        <label><span>实放水量方</span><input v-model.number="gateForm.实放水量方" type="number" min="0.1" step="0.1" required /></label>
        <label><span>幂等键（同次开闸请求）</span><input v-model="gateForm.幂等键" placeholder="REQ-20261211-01" required /></label>
        <label><span>管水员</span><input v-model="gateForm.管水员" /></label>
        <button class="btn primary" type="submit">登记开闸</button>
      </form>

      <form class="card" @submit.prevent="onRetry">
        <h4>⑥ 中断答复后同次请求重试</h4>
        <label><span>幂等键</span><input v-model="retryForm.幂等键" required /></label>
        <button class="btn primary" type="submit">重试（实放只记一次）</button>
      </form>
    </div>

    <div v-if="comparison" class="card compare-box" data-testid="compare-result">
      <h4>对照结论：{{ comparison.对照结论 }}（{{ comparison.是否可开闸 ? '可开闸' : '不可开闸' }}）</h4>
      <ul class="kv">
        <li>原联 {{ comparison.原联编号 }} · {{ comparison.田块编号 }} {{ comparison.地段名称 }}</li>
        <li>实测 {{ comparison.实测积水厘米 }} 厘米 / 上限 {{ comparison.阈值上限厘米 }} 厘米</li>
        <li>田块端状态：<b>{{ comparison.田块端状态 }}</b>（原联{{ comparison.田块端原联可用 ? '可用' : '不可用' }}）</li>
        <li>灌溉端状态：<b>{{ comparison.灌溉端状态 }}</b>（原联{{ comparison.灌溉端原联可用 ? '可用' : '不可用' }}）</li>
        <li>更正单：{{ comparison.更正单编号 || '无' }} / {{ comparison.更正单状态 }} / 已确认：{{ comparison.更正是否已确认 ? '是' : '否' }}</li>
      </ul>
      <ul class="reasons">
        <li v-for="(reason, index) in comparison.原因说明" :key="index">{{ reason }}</li>
      </ul>
    </div>

    <h4 class="ledger-title">灌溉端核定同步联（原联）台账</h4>
    <div class="table-scroll"><table class="data-table">
      <thead><tr><th>原联编号</th><th>核定单</th><th>田块</th><th>地段</th><th>实测</th><th>上限</th><th>状态</th><th>办理</th></tr></thead>
      <tbody>
        <tr v-for="row in syncs" :key="String(row.id)" :data-status="String(row.status)">
          <td>{{ row.原联编号 }}</td><td>{{ row.核定单编号 }}</td><td>{{ row.田块编号 }}</td><td>{{ row.地段名称 }}</td>
          <td>{{ row.实测积水厘米 }}</td><td>{{ row.阈值上限厘米 }}</td><td>{{ row.status }}</td>
          <td class="row-actions">
            <button v-if="row.status === '待同步'" class="link" type="button" @click="onConfirmSync(row.id)">确认接收</button>
            <button v-if="row.status !== '待同步'" class="link" type="button" @click="fillCompare(String(row.原联编号))">对照</button>
          </td>
        </tr>
      </tbody>
    </table></div>

    <h4 class="ledger-title">开闸请求与放水回执台账</h4>
    <div class="table-scroll"><table class="data-table">
      <thead><tr>
        <th>开闸单号</th><th>回执号</th><th>原联</th><th>田块</th><th>地段</th>
        <th>实测厘米</th><th>上限厘米</th><th>实放方</th><th>办理时间</th><th>幂等键</th>
      </tr></thead>
      <tbody>
        <tr v-for="row in gates" :key="String(row.id)">
          <td>{{ row.开闸单号 }}</td><td>{{ row.放水回执号 || '—' }}</td><td>{{ row.关联原联 }}</td>
          <td>{{ row.田块编号 }}</td><td>{{ row.地段名称 }}</td><td>{{ row.实测积水厘米 }}</td>
          <td>{{ row.阈值上限厘米 }}</td><td>{{ row.申请水量方 }}</td><td>{{ row.开闸时间 }}</td><td>{{ row.幂等键 }}</td>
        </tr>
        <tr v-if="!gates.length"><td colspan="10" class="empty-state">暂无开闸记录</td></tr>
      </tbody>
    </table></div>
    <div class="table-scroll"><table class="data-table receipt-table">
      <thead><tr><th>回执编号</th><th>开闸单</th><th>原联</th><th>地段</th><th>实测厘米</th><th>上限厘米</th><th>实放方</th><th>办理时间</th></tr></thead>
      <tbody>
        <tr v-for="row in receipts" :key="String(row.id)">
          <td>{{ row.回执编号 }}</td><td>{{ row.开闸单号 }}</td><td>{{ row.关联原联 }}</td><td>{{ row.地段名称 }}</td>
          <td>{{ row.实测积水厘米 }}</td><td>{{ row.阈值上限厘米 }}</td><td>{{ row.实放水量方 }}</td><td>{{ row.办理时间 }}</td>
        </tr>
      </tbody>
    </table></div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  compareStatus,
  confirmCorrection,
  confirmForm,
  confirmSync,
  confirmThreshold,
  issueForm,
  openGate,
  retryGate,
  setThreshold,
  submitCorrection,
  submitForm,
  submitThreshold,
  syncForm,
  type CompareResult,
} from '@/api/reirrigate'
import type { EntryRow } from '@/data/types'

const rules = ref<EntryRow[]>([])
const forms = ref<EntryRow[]>([])
const syncs = ref<EntryRow[]>([])
const gates = ref<EntryRow[]>([])
const receipts = ref<EntryRow[]>([])
const comparison = ref<CompareResult | null>(null)
const message = ref('')
const messageOk = ref(true)

const thresholdForm = reactive({ 田块编号: 'FIEL-0801', 地段名称: '', 积水上限厘米: 8 })
const formForm = reactive({ 田块编号: 'FIEL-0801', 地段名称: '', 实测积水厘米: 7 })
const correctionForm = reactive({ 原联编号: '', 实测积水厘米: 9, 更正原因: '' })
const compareForm = reactive({ 原联编号: '' })
const gateForm = reactive({ 原联编号: '', 实放水量方: 6, 幂等键: '', 管水员: '' })
const retryForm = reactive({ 幂等键: '' })

function notify(ok: boolean, text: string) {
  messageOk.value = ok
  message.value = text
}

async function reload() {
  const [rulePage, formPage, syncPage, gatePage, receiptPage] = await Promise.all([
    listEntries('fieldrule'),
    listEntries('reirrform'),
    listEntries('irrisync'),
    listEntries('irrgate'),
    listEntries('irrreceipt'),
  ])
  rules.value = rulePage.items
  forms.value = formPage.items
  syncs.value = syncPage.items
  gates.value = gatePage.items
  receipts.value = receiptPage.items
}

async function run(label: string, task: () => Promise<{ ok: boolean; message?: string }>) {
  try {
    const result = await task()
    notify(result.ok, result.message || `${label}已受理`)
    await reload()
  } catch (error) {
    notify(false, error instanceof Error ? error.message : `${label}失败`)
  }
}

function onSetThreshold() {
  void run('阈值录入', () =>
    setThreshold(thresholdForm.田块编号, thresholdForm.地段名称, Number(thresholdForm.积水上限厘米)))
}

function onThresholdAction(id: number, kind: 'submit' | 'confirm') {
  void run('阈值办理', () => (kind === 'submit' ? submitThreshold(id) : confirmThreshold(id)))
}

function onIssueForm() {
  void run('核定单出具', () =>
    issueForm(formForm.田块编号, formForm.地段名称, Number(formForm.实测积水厘米)))
}

function onFormAction(id: number, kind: 'submit' | 'confirm') {
  void run('核定单办理', () => (kind === 'submit' ? submitForm(id) : confirmForm(id)))
}

function onSync(docketNo: string) {
  void run('核定同步', () => syncForm(docketNo))
}

function onSubmitCorrection() {
  void run('更正提交', () =>
    submitCorrection(correctionForm.原联编号, Number(correctionForm.实测积水厘米), correctionForm.更正原因))
}

function onConfirmCorrection(id: number) {
  void run('更正确认', () => confirmCorrection(id))
}

function onConfirmSync(id: number) {
  void run('接收确认', () => confirmSync(id))
}

function fillCompare(yuanlianNo: string) {
  compareForm.原联编号 = yuanlianNo
  void onCompare()
}

async function onCompare() {
  try {
    comparison.value = await compareStatus(compareForm.原联编号)
    notify(true, `对照完成：${comparison.value.对照结论}`)
  } catch (error) {
    notify(false, error instanceof Error ? error.message : '对照失败')
  }
}

function onOpenGate() {
  void run('开闸登记', async () => {
    const result = await openGate(
      gateForm.原联编号, Number(gateForm.实放水量方), gateForm.幂等键, gateForm.管水员)
    if (result.idempotent_replay) {
      return { ok: true, message: `幂等重试命中首次结果：${result.message || ''}` }
    }
    return { ok: result.ok, message: result.message }
  })
}

function onRetry() {
  void run('开闸重试', () => retryGate(retryForm.幂等键))
}

onMounted(reload)
</script>

<style scoped>
.panel-title {
  margin: 20px 0 10px;
  padding-left: 8px;
  border-left: 4px solid #2f6f4f;
}
.panel-title.irrigation {
  border-left-color: #2563a8;
}
.panel-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 12px;
}
.card {
  background: #fff;
  border: 1px solid #d9e2dd;
  border-radius: 8px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.card h4 {
  margin: 0 0 4px;
  font-size: 14px;
}
.card label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  color: #41524a;
}
.card input {
  padding: 6px 8px;
  border: 1px solid #c4d2ca;
  border-radius: 6px;
}
.ledger-title {
  margin: 18px 0 8px;
  font-size: 14px;
  color: #33473d;
}
.notice {
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
}
.notice.ok {
  background: #e8f5ec;
  color: #23603b;
  border: 1px solid #b7ddc4;
}
.notice.err {
  background: #fdecec;
  color: #9c2b2b;
  border: 1px solid #f0c2c2;
}
.compare-box {
  margin: 12px 0;
  border-color: #2563a8;
}
.kv,
.reasons {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.8;
}
.reasons {
  color: #8a5a17;
}
.muted {
  color: #93a09a;
}
.link.danger {
  color: #b03a3a;
}
.receipt-table {
  margin-top: 10px;
}
</style>
