<template>
  <section class="page evidence-signoff">
    <header class="page-head">
      <div>
        <h2>签回接收窗口</h2>
        <p class="page-desc">
          接收单位按纸面逐份签名后回站登记。同一纸联重复提交只记一次，未签材料可继续办理。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/evidence">证据办理包列表</RouterLink>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="loadByHandover">
      <label class="filter-item">
        <span>交接号</span>
        <input v-model="handoverNo" data-testid="signoff-handover-no" placeholder="纸联上的交接号" />
      </label>
      <button class="btn primary" data-testid="signoff-load" type="submit">调出原出包文件</button>
    </form>

    <p v-if="loadMessage" class="muted" data-testid="signoff-load-message">{{ loadMessage }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="signoff-error">{{ errorMessage }}</p>

    <form v-if="pkg" class="signoff-card" @submit.prevent="submit">
      <h3>
        交接号 {{ pkg.交接号 }} · 第{{ pkg.package_version }}版
        <span class="badge">{{ pkg.status }}</span>
      </h3>
      <p class="muted">
        接收单位：{{ pkg.接收单位 }}　线索：{{ pkg.线索编号 }}　路线：{{ pkg.route_name }}
      </p>
      <p class="muted">文件指纹 {{ pkg.snapshot_hash.slice(0, 24) }}…（签回结果将绑定到这一版文件）</p>

      <div class="form-row">
        <label>
          <span>纸联编号</span>
          <input v-model="slipNo" data-testid="signoff-slip-no" required placeholder="如 PAPER-001" />
        </label>
        <label>
          <span>接收单位</span>
          <input
            v-model="receiverUnit"
            data-testid="signoff-receiver"
            required
            :placeholder="pkg.接收单位"
          />
        </label>
        <label>
          <span>登记人</span>
          <input v-model="operator" data-testid="signoff-operator" placeholder="接收窗口经办人" />
        </label>
      </div>

      <table class="data-table">
        <thead>
          <tr>
            <th>材料编号</th>
            <th>名称</th>
            <th>版本</th>
            <th>纸面签名</th>
            <th>实物状态</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="entry in entries" :key="entry.material_no">
            <td>{{ entry.material_no }}</td>
            <td>{{ entry.名称 }}</td>
            <td>第{{ entry.版本 }}版</td>
            <td>
              <label>
                <input
                  v-model="entry.signed"
                  type="checkbox"
                  :data-testid="`signoff-signed-${entry.material_no}`"
                />
                {{ entry.signed ? '已签' : '未签' }}
              </label>
            </td>
            <td>
              <select
                v-model="entry.physical"
                :data-testid="`signoff-physical-${entry.material_no}`"
              >
                <option value="已交">已交</option>
                <option value="待补正">待补正</option>
              </select>
            </td>
          </tr>
        </tbody>
      </table>

      <label class="create-field">
        <span>备注</span>
        <input v-model="remark" data-testid="signoff-remark" placeholder="纸联迟到、补正说明等" />
      </label>

      <div class="page-actions">
        <button class="btn primary" data-testid="signoff-submit" type="submit" :disabled="submitting">
          {{ submitting ? '登记中…' : '登记签回' }}
        </button>
        <button class="btn" type="button" @click="downloadOriginal">下载原出包文件</button>
      </div>
    </form>

    <p v-if="resultMessage" class="result-message" data-testid="signoff-result">{{ resultMessage }}</p>

    <section v-if="signoffs.length" class="signoff-history">
      <h3>本交接号已登记签回</h3>
      <table class="data-table">
        <thead>
          <tr>
            <th>纸联编号</th>
            <th>签收单位</th>
            <th>对应交接号</th>
            <th>包版本</th>
            <th>登记时间</th>
            <th>状态</th>
            <th>材料</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="signoff in signoffs" :key="signoff.id">
            <td>{{ signoff.纸联编号 }}</td>
            <td>{{ signoff.签收单位 }}</td>
            <td>{{ signoff.交接号 }}</td>
            <td>第{{ signoff.package_version }}版</td>
            <td>{{ signoff.登记时间 }}</td>
            <td>{{ signoff.状态 }}</td>
            <td>
              <span v-for="entry in signoff.entries" :key="entry.材料编号" class="material-chip">
                {{ entry.材料编号 }}：{{ entry.签字 }}/{{ entry.实物 }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="download-lookup">
      <h3>按纸联编号找回原出包文件</h3>
      <p class="muted">
        登记中断后重试，可按纸联上的编号找回原交接号并从下载记录重新下载未修改的原件。
      </p>
      <form class="filter-bar" @submit.prevent="lookupBySlip">
        <label class="filter-item">
          <span>纸联编号</span>
          <input v-model="lookupSlip" data-testid="lookup-slip-no" placeholder="如 PAPER-001" />
        </label>
        <button class="btn" data-testid="lookup-submit" type="submit">按纸联查找</button>
      </form>
      <p v-if="lookupMessage" class="muted" data-testid="lookup-message">{{ lookupMessage }}</p>
      <table v-if="downloadRecords.length" class="data-table">
        <thead>
          <tr>
            <th>交接号</th>
            <th>版本</th>
            <th>线索编号</th>
            <th>下载人</th>
            <th>下载时间</th>
            <th>文件指纹</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="record in downloadRecords" :key="record.id">
            <td>{{ record.交接号 }}</td>
            <td>第{{ record.package_version }}版</td>
            <td>{{ record.线索编号 }}</td>
            <td>{{ record.下载人 || '—' }}</td>
            <td>{{ record.下载时间 }}</td>
            <td>{{ record.文件指纹.slice(0, 16) }}…</td>
            <td>
              <button class="link" type="button" @click="recoverOriginal(record.交接号)">
                重新下载原件
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import {
  downloadEvidencePackage,
  getEvidencePackage,
  listDownloadRecords,
  listSignoffs,
  registerSignoff,
  type DownloadRecord,
  type EvidencePackage,
  type Signoff,
} from '@/api/evidence-service'

type EditableEntry = {
  material_no: string
  名称: string
  版本: number
  signed: boolean
  physical: string
}

const route = useRoute()
const handoverNo = ref<string>(typeof route.query.handover_no === 'string' ? route.query.handover_no : '')
const slipNo = ref<string>(typeof route.query.slip_no === 'string' ? route.query.slip_no : '')
const receiverUnit = ref('')
const operator = ref('')
const remark = ref('')
const loadMessage = ref('')
const errorMessage = ref('')
const resultMessage = ref('')
const submitting = ref(false)
const pkg = ref<EvidencePackage | null>(null)
const entries = ref<EditableEntry[]>([])
const signoffs = ref<Signoff[]>([])
const lookupSlip = ref('')
const lookupMessage = ref('')
const downloadRecords = ref<DownloadRecord[]>([])

async function loadByHandover() {
  errorMessage.value = ''
  resultMessage.value = ''
  loadMessage.value = ''
  const no = handoverNo.value.trim()
  if (!no) {
    errorMessage.value = '请填写纸联上的交接号'
    return
  }
  try {
    const result = await getEvidencePackage(no)
    pkg.value = result.package
    receiverUnit.value = result.package.接收单位
    entries.value = result.package.materials.map((material) => ({
      material_no: material.材料编号,
      名称: material.名称,
      版本: material.版本,
      signed: true,
      physical: '已交',
    }))
    loadMessage.value =
      `${result.message}；出包时材料共 ${result.package.material_count} 份，` +
      (result.package.is_latest ? '这是该线索当前最新包' : `该包已被 ${result.package.superseded_by} 取代，签回只对原文件有效`)
    await loadSignoffs(no)
  } catch (error) {
    pkg.value = null
    entries.value = []
    signoffs.value = []
    errorMessage.value = error instanceof Error ? error.message : '原出包文件读取失败'
  }
}

async function loadSignoffs(no: string) {
  try {
    const result = await listSignoffs({ handover_no: no })
    signoffs.value = result.signoffs
  } catch {
    signoffs.value = []
  }
}

async function submit() {
  if (!pkg.value) return
  submitting.value = true
  errorMessage.value = ''
  resultMessage.value = ''
  try {
    const result = await registerSignoff({
      handover_no: pkg.value.交接号,
      slip_no: slipNo.value.trim(),
      receiver_unit: receiverUnit.value.trim(),
      entries: entries.value.map((entry) => ({
        material_no: entry.material_no,
        signed: entry.signed,
        physical: entry.physical,
      })),
      operator: operator.value,
      remark: remark.value,
    })
    resultMessage.value = result.message
    await loadByHandoverAfterSignoff()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '签回登记失败'
  } finally {
    submitting.value = false
  }
}

async function loadByHandoverAfterSignoff() {
  const no = handoverNo.value.trim()
  try {
    const result = await getEvidencePackage(no)
    pkg.value = result.package
    await loadSignoffs(no)
  } catch {
    // 登记成功后刷新失败不影响结果提示
  }
}

async function lookupBySlip() {
  lookupMessage.value = ''
  errorMessage.value = ''
  try {
    const result = await listDownloadRecords({ slip_no: lookupSlip.value.trim() })
    downloadRecords.value = result.records
    lookupMessage.value = result.message
    if (result.handover_no) handoverNo.value = result.handover_no
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '下载记录读取失败'
  }
}

async function downloadOriginal() {
  if (!pkg.value) return
  try {
    await downloadEvidencePackage(pkg.value.交接号, operator.value || '接收窗口')
    loadMessage.value = `已重新下载交接号「${pkg.value.交接号}」原件`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '下载失败'
  }
}

async function recoverOriginal(no: string) {
  try {
    await downloadEvidencePackage(no, operator.value || '接收窗口')
    lookupMessage.value = `已按下载记录重新下载交接号「${no}」原件`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '下载失败'
  }
}

watch(handoverNo, () => {
  if (!pkg.value) return
  void loadSignoffs(handoverNo.value.trim())
})

onMounted(() => {
  if (handoverNo.value) void loadByHandover()
})
</script>

<style scoped>
.signoff-card, .signoff-history, .download-lookup {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
  margin-bottom: 14px;
}
.form-row { display: flex; flex-wrap: wrap; gap: 12px; margin: 10px 0; }
.form-row label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.form-row input { padding: 6px 10px; border: 1px solid var(--border); border-radius: 6px; }
.badge { font-size: 12px; background: #eef2ff; color: #3730a3; border-radius: 10px; padding: 2px 8px; margin-left: 6px; }
.material-chip { display: inline-block; margin: 0 6px 4px 0; font-size: 12px; background: #f1f5f9; border-radius: 6px; padding: 2px 6px; }
.muted { color: var(--muted); font-size: 12px; }
.result-message { color: #166534; font-size: 13px; }
</style>
