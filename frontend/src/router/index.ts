import { createRouter, createWebHistory } from 'vue-router'

import CrossDashboard from '@/views/CrossDashboard.vue'
import EvidencePackagesView from '@/views/EvidencePackagesView.vue'
import EvidenceSignoffView from '@/views/EvidenceSignoffView.vue'
import IllegalClueDetailView from '@/views/IllegalClueDetailView.vue'
import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/cross', name: 'cross-dashboard', component: CrossDashboard },
    // 固定路径必须排在 /:moduleKey 之前
    { path: '/evidence', name: 'evidence-packages', component: EvidencePackagesView },
    { path: '/evidence/signoff', name: 'evidence-signoff', component: EvidenceSignoffView },
    {
      path: '/illegal_clue/:clueId',
      name: 'illegal-clue-detail',
      component: IllegalClueDetailView,
      props: true,
    },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
