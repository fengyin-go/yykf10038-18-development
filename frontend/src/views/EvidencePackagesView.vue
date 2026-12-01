<template>
  <section class="page evidence-page">
    <header class="page-head">
      <div>
        <h2>证据办理包</h2>
        <p class="page-desc">
          按巡护线路查看已出具的离线移交包，可下载原件并查看出包当时的线路、证据与接收方快照。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="evidence-refresh" type="button" @click="reload">刷新</button>
        <RouterLink class="btn" to="/evidence/signoff">签回接收窗口</RouterLink>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>巡护路线</span>
        <select v-model="routeId" data-testid="evidence-route">
          <option value="">全部路线</option>
          <option v-for="route in routes" :key="route.id" :value="String(route.id)">
            {{ route.路线名称 }}
          </option>
        </select>
      </label>
      <label class="filter-item">
        <span>线索编号</span>
        <input v-model="clueNo" data-testid="evidence-clue-no" placeholder="按线索编号检索" />
      </label>
      <label class="filter-item">
        <span>交接号</span>
        <input v-model="handoverNo" data-testid="evidence-handover-no" placeholder="按交接号检索" />
      </label>
      <button class="btn primary" data-testid="evidence-query" type="submit">查询</button>
      <button class="btn ghost" data-testid="evidence-reset" type="button" @click="reset">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th>交接号</th>
          <th>包版本</th>
          <th>线索编号</th>
          <th>路线名称</th>
          <th>接收单位</th>
          <th>出包时间</th>
          <th>包状态</th>
          <th>是否最新</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="pkg in packages"
          :key="pkg.交接号"
          :data-testid="`evidence-row-${pkg.交接号}`"
        >
          <td>{{ pkg.交接号 }}</td>
          <td>第{{ pkg.package_version }}版</td>
          <td>{{ pkg.线索编号 }}</td>
          <td>{{ pkg.route_name }}</td>
          <td>{{ pkg.接收单位 }}</td>
          <td>{{ pkg.出包时间 }}</td>
          <td>
            {{ pkg.status }}
            <span v-if="pkg.superseded_by" class="muted">（已被 {{ pkg.superseded_by }} 取代）</span>
          </td>
          <td>{{ pkg.is_latest ? '是' : '否（历史件）' }}</td>
          <td class="row-actions">
            <button class="link" type="button" @click="openPackage(pkg)">查看快照</button>
            <button
              class="link"
              :data-testid="`evidence-download-${pkg.交接号}`"
              type="button"
              @click="downloadPackage(pkg.交接号)"
            >
              下载原件
            </button>
            <RouterLink
              class="link"
              :to="`/evidence/signoff?handover_no=${pkg.交接号}`"
            >
              签回登记
            </RouterLink>
            <RouterLink class="link" :to="`/illegal_clue/${pkg.clue_id}`">线索详情</RouterLink>
          </td>
        </tr>
        <tr v-if="!packages.length">
          <td :colspan="9" class="empty-state">
            暂无证据办理包，可在违法线索中出具离线办理包
          </td>
        </tr>
      </tbody>
    </table>

    <p class="page-foot">
      <span>{{ message || `共 ${packages.length} 个办理包` }}</span>
      <span v-if="errorMessage" class="error-text" data-testid="evidence-error">{{ errorMessage }}</span>
    </p>

    <div v-if="activePackage" class="modal-backdrop" data-testid="evidence-snapshot-modal">
      <div class="modal evidence-modal">
        <h3>出包快照 · {{ activePackage.交接号 }}</h3>
        <p class="muted">
          第{{ activePackage.package_version }}版，出包时间 {{ activePackage.出包时间 }}，
          文件指纹 {{ activePackage.snapshot_hash.slice(0, 16) }}…
        </p>
        <h4>关联线路</h4>
        <dl class="snapshot-grid">
          <template v-for="(value, key) in activePackage.snapshot.线路" :key="key">
            <dt>{{ key }}</dt>
            <dd>{{ value }}</dd>
          </template>
        </dl>
        <h4>接收方</h4>
        <p>{{ activePackage.snapshot.接收方.单位 }}</p>
        <h4>证据材料（{{ activePackage.material_count }} 份）</h4>
        <table class="data-table">
          <thead>
            <tr><th>材料编号</th><th>名称</th><th>类型</th><th>版本</th><th>说明</th></tr>
          </thead>
          <tbody>
            <tr v-for="material in activePackage.snapshot.证据材料" :key="material.材料编号">
              <td>{{ material.材料编号 }}</td>
              <td>{{ material.名称 }}</td>
              <td>{{ material.类型 }}</td>
              <td>第{{ material.版本 }}版</td>
              <td>{{ material.说明 }}</td>
            </tr>
          </tbody>
        </table>
        <p class="muted">历史包快照不随后续材料更正而变化。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="activePackage = null">关闭</button>
          <button class="btn primary" type="button" @click="downloadPackage(activePackage.交接号)">
            下载原件
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listEntries } from '@/api/backend-service'
import {
  downloadEvidencePackage,
  listEvidencePackages,
  type EvidencePackage,
} from '@/api/evidence-service'

const route = useRoute()
const router = useRouter()
const packages = ref<EvidencePackage[]>([])
const routes = ref<{ id: number; 路线名称: string }[]>([])
const routeId = ref<string>(typeof route.query.route_id === 'string' ? route.query.route_id : '')
const clueNo = ref<string>('')
const handoverNo = ref<string>(
  typeof route.query.handover_no === 'string' ? route.query.handover_no : '',
)
const message = ref('')
const errorMessage = ref('')
const activePackage = ref<EvidencePackage | null>(null)

async function reload() {
  errorMessage.value = ''
  try {
    const params: { route_id?: number; handover_no?: string } = {}
    if (routeId.value) params.route_id = Number(routeId.value)
    if (handoverNo.value.trim()) params.handover_no = handoverNo.value.trim()
    const result = await listEvidencePackages(params)
    let items = result.packages
    if (clueNo.value.trim()) {
      items = items.filter((pkg) => pkg.线索编号.includes(clueNo.value.trim()))
    }
    packages.value = items
    message.value = result.message
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '证据办理包读取失败'
  }
}

async function loadRoutes() {
  const payload = await listEntries('patrol_route', {})
  routes.value = payload.items.map((row) => ({ id: Number(row.id), 路线名称: String(row.路线名称) }))
}

function openPackage(pkg: EvidencePackage) {
  activePackage.value = pkg
}

async function downloadPackage(no: string) {
  errorMessage.value = ''
  try {
    await downloadEvidencePackage(no, '路线取证列表')
    message.value = `已下载交接号「${no}」离线原件`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '下载失败'
  }
}

function reset() {
  routeId.value = ''
  clueNo.value = ''
  handoverNo.value = ''
  void router.replace({ path: '/evidence' })
  void reload()
}

watch(routeId, () => void reload())

onMounted(async () => {
  await loadRoutes()
  await reload()
})
</script>

<style scoped>
.evidence-modal { width: min(820px, 100%); }
.snapshot-grid { display: grid; grid-template-columns: 120px 1fr; gap: 4px 10px; }
.snapshot-grid dt { color: var(--muted); font-size: 12px; }
.snapshot-grid dd { margin: 0; font-size: 13px; }
.muted { color: var(--muted); font-size: 12px; }
</style>
