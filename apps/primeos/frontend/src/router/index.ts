import { createRouter, createWebHistory } from 'vue-router'
import { fetchSession, isLoggedIn, session } from '../session'
import { loadPlatform, platform } from '../platform'

const placeholder = (title: string, phase?: string) => ({
  component: () => import('../pages/ComingSoon.vue'),
  props: { title, phase },
})

const routes = [
  {
    path: '/prime-os/login',
    name: 'Login',
    component: () => import('../pages/Login.vue'),
  },
  {
    path: '/prime-os',
    name: 'Dashboard',
    component: () => import('../pages/ExecutiveDashboard.vue'),
  },
  {
    path: '/prime-os/workspace',
    name: 'Workspace',
    ...placeholder('My Workspace', 'in a later phase'),
  },
  // Development
  {
    path: '/prime-os/land-parcels',
    name: 'LandParcels',
    component: () => import('../pages/LandParcels.vue'),
  },
  {
    path: '/prime-os/projects',
    name: 'Projects',
    component: () => import('../pages/Projects.vue'),
  },
  {
    path: '/prime-os/construction',
    name: 'Construction',
    component: () => import('../pages/Construction.vue'),
  },
  {
    path: '/prime-os/engineering',
    name: 'Engineering',
    component: () => import('../pages/Engineering.vue'),
  },
  {
    path: '/prime-os/procurement',
    name: 'Procurement',
    component: () => import('../pages/Procurement.vue'),
  },
  {
    path: '/prime-os/inventory',
    name: 'Inventory',
    component: () => import('../pages/Inventory.vue'),
  },
  // Sales & Customers
  {
    path: '/prime-os/crm',
    name: 'CRM',
    component: () => import('../pages/CRM.vue'),
  },
  {
    path: '/prime-os/studio',
    name: 'Studio',
    component: () => import('../pages/Studio.vue'),
  },
  {
    path: '/prime-os/sales-pipeline',
    name: 'SalesPipeline',
    component: () => import('../pages/SalesPipeline.vue'),
  },
  {
    path: '/prime-os/sales-agents',
    name: 'SalesAgents',
    component: () => import('../pages/SalesAgents.vue'),
  },
  {
    path: '/prime-os/properties',
    name: 'Properties',
    component: () => import('../pages/Properties.vue'),
  },
  {
    path: '/prime-os/collections',
    name: 'Collections',
    component: () => import('../pages/Collections.vue'),
  },
  {
    path: '/prime-os/payment-plans',
    name: 'PaymentPlans',
    component: () => import('../pages/PaymentPlans.vue'),
  },
  {
    path: '/prime-os/handover',
    name: 'Handover',
    component: () => import('../pages/Handover.vue'),
  },
  // Group Operations
  {
    path: '/prime-os/finance',
    name: 'Finance',
    component: () => import('../pages/Finance.vue'),
  },
  {
    path: '/prime-os/hr',
    name: 'HR',
    component: () => import('../pages/HR.vue'),
  },
  {
    path: '/prime-os/legal',
    name: 'Legal',
    component: () => import('../pages/Legal.vue'),
  },
  {
    path: '/prime-os/documents',
    name: 'Documents',
    component: () => import('../pages/Documents.vue'),
  },
  {
    path: '/prime-os/customer-service',
    name: 'CustomerService',
    component: () => import('../pages/CustomerService.vue'),
  },
  // Intelligence
  {
    path: '/prime-os/ai-command-centre',
    name: 'AICommandCentre',
    ...placeholder('AI Command Centre', 'Phase 7'),
  },
  {
    path: '/prime-os/reports',
    name: 'Reports',
    component: () => import('../pages/Reports.vue'),
  },
  // System
  {
    path: '/prime-os/admin-panel',
    name: 'AdminPanel',
    component: () => import('../pages/AdminPanel.vue'),
  },
  {
    path: '/prime-os/currency-exchange',
    name: 'CurrencyExchange',
    component: () => import('../pages/CurrencyExchange.vue'),
  },
  {
    path: '/prime-os/platform',
    name: 'Platform',
    component: () => import('../pages/Platform.vue'),
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  if (!session.checked) {
    await fetchSession()
  }
  if (to.name !== 'Login' && !isLoggedIn()) {
    return { name: 'Login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'Login' && isLoggedIn()) {
    return { name: 'Dashboard' }
  }
  if (to.name !== 'Login') {
    // The platform's own site has one screen, the console; a business's site has every screen but it.
    await loadPlatform()
    if (platform.platform && to.name !== 'Platform') return { name: 'Platform' }
    if (!platform.platform && to.name === 'Platform') return { name: 'Dashboard' }
  }
  return true
})

export default router
