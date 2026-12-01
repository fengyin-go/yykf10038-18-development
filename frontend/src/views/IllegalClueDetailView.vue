<template>
  <section class="page clue-detail">
    <header class="page-head">
      <div>
        <h2>违法线索详情</h2>
        <p class="page-desc">核对证据办理包签回情况，并在全部材料生效后办理审核移交。</p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" :to="readiness?.最新交接号 ? `/evidence?handover_no=${readiness.最新交接号}` : '/evidence'">
          证据办理包
        </RouterLink>
        <RouterLink class="btn" to="/illegal_clue">返回线索列表</RouterLink>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="clue-detail-error">{{ errorMessage }}</p>

    <template v-if="clue">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">线索编号</span>
          <strong class="stat-value">{{ clue.线索编号 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">当前状态</span>
          <strong class="stat-value">{{ clue.status }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">移交单位</span>
          <strong class="stat-value">{{ clue.移交单位 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">生效交接号</span>
          <strong class="stat-value">{{ clue.生效交接号 || '—' }}</strong>
        </article>
      </div>

      <section class="detail-card">
        <h3>线索信息</h3>
        <dl class="snapshot-grid">
          <dt>违法类型</dt><dd>{{ clue.违法类型 }}</dd>
          <dt>发现地点</dt><dd>{{ clue.发现地点 }}</dd>
          <dt>发现时间</dt><dd>{{ clue.发现时间 }}</dd>
          <dt>取证情况</dt><dd>{{ clue.取证情况 }}</dd>
          <dt>备注说明</dt><dd>{{ clue.备注说明 }}</dd>
        </dl>
      </section>

      <section class="detail-card" data-testid="clue-evidence">
        <h3>取证材料</h3>
        <p class="muted">巡护员可在此更正材料说明；更正后版本递增，已出包快照不动，须随新包重新签回。</p>
        <table class="data-table">
          <thead>
            <tr><th>材料编号</th><th>名称</th><th>类型</th><th>版本</th><th>说明</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="material in materials" :key="material.材料编号">
              <td>{{ material.材料编号 }}</td>
              <td>{{ material.名称 }}</td>
              <td>{{ material.类型 }}</td>
              <td>第{{ material.版本 }}版</td>
              <td>{{ material.说明 }}</td>
              <td>
                <button class="link" type="button" @click="startRevise(material)">更正说明</button>
              </td>
            </tr>
          </tbody>
        </table>
        <form v-if="revising" class="revise-form" @submit.prevent="submitRevise">
          <p>更正材料「{{ revising.材料编号 }}」第{{ revising.版本 }}版说明：</p>
          <textarea
            v-model="reviseDescription"
            data-testid="revise-description"
            rows="3"
            required
          />
          <label class="create-field">
            <span>更正原因</span>
            <input v-model="reviseReason" data-testid="revise-reason" placeholder="如照片位置标注错误" />
          </label>
          <div class="page-actions">
            <button class="btn" type="button" @click="revising = null">取消</button>
            <button class="btn primary" data-testid="revise-submit" type="submit">提交更正</button>
          </div>
        </form>
      </section>

      <section class="detail-card" data-testid="clue-handover">
        <h3>证据办理包与移交核对</h3>
        <p class="handover-summary" :class="{ blocked: !readiness?.可办理移交 }">
          {{ readiness?.说明 }}
        </p>
        <p class="muted">
          最新交接号：{{ readiness?.最新交接号 || '—' }}
          （第{{ readiness?.包版本 ?? '—' }}版）
          接收方：{{ readiness?.接收单位 || '—' }}
        </p>

        <table v-if="readiness?.材料核对.length" class="data-table">
          <thead>
            <tr>
              <th>材料编号</th>
              <th>名称</th>
              <th>版本</th>
              <th>签字状态</th>
              <th>实物状态</th>
              <th>来源</th>
              <th>原交接号</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="check in readiness.材料核对" :key="check.材料编号">
              <td>{{ check.材料编号 }}</td>
              <td>{{ check.材料名称 }}</td>
              <td>第{{ check.版本 }}版</td>
              <td>{{ check.签字状态 }}</td>
              <td>{{ check.实物状态 }}</td>
              <td>
                <span :class="{ 'carried': check.来源 === '旧包沿用', 'missing': check.来源 === '未签' }">
                  {{ check.来源 }}
                </span>
              </td>
              <td>{{ check.原交接号 }}</td>
            </tr>
          </tbody>
        </table>

        <div v-if="readiness?.待补正材料.length" class="pending-list" data-testid="pending-list">
          <h4>待补正</h4>
          <p v-for="item in readiness.待补正材料" :key="item.材料编号">
            {{ item.材料编号 }}：{{ item.待补正原因 }}
          </p>
        </div>

        <div class="page-actions">
          <button
            class="btn primary"
            data-testid="approve-transfer"
            type="button"
            :disabled="transferring"
            @click="approveTransfer"
          >
            {{ transferring ? '办理中…' : '审核移交' }}
          </button>
          <button
            class="btn"
            type="button"
            :disabled="!readiness?.最新交接号"
            @click="issuePackage"
          >
            {{ readiness?.最新交接号 ? '重新出包（含更正材料）' : '出具证据办理包' }}
          </button>
          <RouterLink
            v-if="readiness?.最新交接号"
            class="btn"
            :to="`/evidence/signoff?handover_no=${readiness.最新交接号}`"
          >
            签回登记
          </RouterLink>
        </div>
        <p v-if="actionMessage" class="result-message" data-testid="clue-action-result">{{ actionMessage }}</p>
      </section>

      <section v-if="readiness?.旧包签回.length" class="detail-card" data-testid="old-signoffs">
        <h3>旧包签回（迟到纸联）</h3>
        <table class="data-table">
          <thead>
            <tr><th>纸联编号</th><th>交接号</th><th>包版本</th><th>签收单位</th><th>登记时间</th><th>材料</th></tr>
          </thead>
          <tbody>
            <tr v-for="signoff in readiness.旧包签回" :key="signoff.id">
              <td>{{ signoff.纸联编号 }}</td>
              <td>{{ signoff.交接号 }}</td>
              <td>第{{ signoff.package_version }}版</td>
              <td>{{ signoff.签收单位 }}</td>
              <td>{{ signoff.登记时间 }}</td>
              <td>
                <span v-for="entry in signoff.entries" :key="entry.材料编号" class="material-chip">
                  {{ entry.材料编号 }}：{{ entry.签字 }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="detail-card">
        <h3>办理包历史</h3>
        <table class="data-table">
          <thead>
            <tr><th>交接号</th><th>版本</th><th>接收单位</th><th>出包时间</th><th>状态</th><th>是否最新</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="pkg in packages" :key="pkg.交接号">
              <td>{{ pkg.交接号 }}</td>
              <td>第{{ pkg.package_version }}版</td>
              <td>{{ pkg.接收单位 }}</td>
              <td>{{ pkg.出包时间 }}</td>
              <td>{{ pkg.status }}</td>
              <td>{{ pkg.is_latest ? '是' : '否' }}</td>
              <td>
                <button class="link" type="button" @click="downloadPackage(pkg.交接号)">下载原件</button>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section v-if="clue.移交记录?.length" class="detail-card" data-testid="transfer-history">
        <h3>实际生效的移交</h3>
        <table class="data-table">
          <thead>
            <tr><th>交接号</th><th>包版本</th><th>接收单位</th><th>办理时间</th><th>内容指纹</th></tr>
          </thead>
          <tbody>
            <tr v-for="(record, index) in clue.移交记录" :key="index">
              <td>{{ record.交接号 }}</td>
              <td>第{{ record.包版本 }}版</td>
              <td>{{ record.接收单位 }}</td>
              <td>{{ record.办理时间 }}</td>
              <td>{{ String(record.内容指纹).slice(0, 16) }}…</td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>

    <div v-if="showIssue" class="modal-backdrop" data-testid="issue-modal">
      <form class="modal" @submit.prevent="submitIssue">
        <h3>出具证据办理包</h3>
        <p class="muted">出包会冻结线路、证据材料和接收方快照，供接收单位离线携带。</p>
        <label class="create-field">
          <span>接收单位</span>
          <input v-model="issueReceiver" data-testid="issue-receiver" required />
        </label>
        <label class="create-field">
          <span>出包人</span>
          <input v-model="issueOperator" data-testid="issue-operator" placeholder="保护站经办人" />
        </label>
        <label class="create-field">
          <span>备注</span>
          <input v-model="issueRemark" data-testid="issue-remark" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showIssue = false">取消</button>
          <button class="btn primary" data-testid="issue-submit" type="submit">确认出包</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  approveClueTransfer,
  downloadEvidencePackage,
  getClueDetail,
  getClueReadiness,
  issueEvidencePackage,
  listEvidenceMaterials,
  listEvidencePackages,
  reviseEvidenceMaterial,
  type EvidenceMaterial,
  type EvidencePackage,
  type Readiness,
} from '@/api/evidence-service'

const props = defineProps<{ clueId: string }>()

const clue = ref<Record<string, any> | null>(null)
const materials = ref<EvidenceMaterial[]>([])
const packages = ref<EvidencePackage[]>([])
const readiness = ref<Readiness | null>(null)
const errorMessage = ref('')
const actionMessage = ref('')
const transferring = ref(false)
const revising = ref<EvidenceMaterial | null>(null)
const reviseDescription = ref('')
const reviseReason = ref('')
const showIssue = ref(false)
const issueReceiver = ref('')
const issueOperator = ref('')
const issueRemark = ref('')

async function reload() {
  errorMessage.value = ''
  try {
    const clueId = Number(props.clueId)
    clue.value = await getClueDetail(clueId)
    materials.value = (await listEvidenceMaterials(clueId)).materials
    packages.value = (await listEvidencePackages({ clue_id: clueId })).packages
    readiness.value = (await getClueReadiness(clueId)).readiness
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '线索详情读取失败'
  }
}

function startRevise(material: EvidenceMaterial) {
  revising.value = material
  reviseDescription.value = material.说明
  reviseReason.value = ''
}

async function submitRevise() {
  if (!revising.value) return
  errorMessage.value = ''
  actionMessage.value = ''
  try {
    const result = await reviseEvidenceMaterial(revising.value.材料编号, {
      clue_id: Number(props.clueId),
      description: reviseDescription.value,
      operator: '巡护员',
      reason: reviseReason.value,
    })
    actionMessage.value = result.message
    revising.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '材料更正失败'
  }
}

async function issuePackage() {
  issueReceiver.value = readiness.value?.接收单位 || clue.value?.移交单位 || ''
  issueOperator.value = '保护站刘涛'
  issueRemark.value = ''
  showIssue.value = true
}

async function submitIssue() {
  errorMessage.value = ''
  actionMessage.value = ''
  try {
    const result = await issueEvidencePackage({
      clue_id: Number(props.clueId),
      receiver_unit: issueReceiver.value.trim(),
      operator: issueOperator.value,
      remark: issueRemark.value,
    })
    showIssue.value = false
    actionMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '出包失败'
  }
}

async function approveTransfer() {
  transferring.value = true
  errorMessage.value = ''
  actionMessage.value = ''
  try {
    const result = await approveClueTransfer(Number(props.clueId))
    if (!result.ok) throw new Error(result.message)
    actionMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '审核移交失败'
  } finally {
    transferring.value = false
  }
}

async function downloadPackage(no: string) {
  try {
    await downloadEvidencePackage(no, '线索详情')
    actionMessage.value = `已下载交接号「${no}」原件`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '下载失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.detail-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
  margin-bottom: 14px;
}
.handover-summary { font-size: 13px; color: #166534; }
.handover-summary.blocked { color: #b42318; }
.snapshot-grid { display: grid; grid-template-columns: 120px 1fr; gap: 4px 10px; }
.snapshot-grid dt { color: var(--muted); font-size: 12px; }
.snapshot-grid dd { margin: 0; font-size: 13px; }
.muted { color: var(--muted); font-size: 12px; }
.result-message { color: #166534; font-size: 13px; }
.pending-list { margin-top: 10px; font-size: 13px; color: #b42318; }
.carried { color: #166534; }
.missing { color: #b42318; }
.material-chip { display: inline-block; margin: 0 6px 4px 0; font-size: 12px; background: #f1f5f9; border-radius: 6px; padding: 2px 6px; }
.revise-form { margin-top: 10px; }
.revise-form textarea { width: 100%; border: 1px solid var(--border); border-radius: 6px; padding: 8px; }
</style>
