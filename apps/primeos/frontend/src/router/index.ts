import { createRouter, createWebHistory } from 'vue-router'
import { fetchSession, isLoggedIn, session } from '../session'
import { loadPlatform, platform, planOpens } from '../platform'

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
  // one home for one buyer, from a link sent on WhatsApp: one of the few screens that need no sign-in
  {
    path: '/prime-os/home/:token',
    name: 'BuyerHome',
    component: () => import('../pages/BuyerHome.vue'),
  },
  // a home offered to one buyer, with its price and payments; for a colleague /offer/example shows how it looks
  {
    path: '/prime-os/offer/:token',
    name: 'OfferPage',
    component: () => import('../pages/OfferPage.vue'),
  },
  // a whole project, for anybody with its address: the page adverts lead to
  {
    path: '/prime-os/see/:key',
    name: 'ProjectPage',
    component: () => import('../pages/ProjectPage.vue'),
  },
  // the same home as a booklet to print or keep, from the same link
  {
    path: '/prime-os/home/:token/brochure',
    name: 'BuyerBrochure',
    component: () => import('../pages/BuyerBrochure.vue'),
  },
  {
    path: '/prime-os',
    name: 'Dashboard',
    component: () => import('../pages/ExecutiveDashboard.vue'),
  },
  {
    path: '/prime-os/panel',
    name: 'ManagementPanel',
    component: () => import('../pages/ManagementPanel.vue'),
  },
  {
    path: '/prime-os/workspace',
    name: 'Workspace',
    component: () => import('../pages/Workspace.vue'),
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
    path: '/prime-os/meetings',
    name: 'Meetings',
    component: () => import('../pages/Meetings.vue'),
  },
  {
    path: '/prime-os/interest',
    name: 'InterestMap',
    component: () => import('../pages/InterestMap.vue'),
  },
  {
    path: '/prime-os/marketing',
    name: 'Marketing',
    component: () => import('../pages/Marketing.vue'),
  },
  {
    path: '/prime-os/practice',
    name: 'PracticeRoom',
    component: () => import('../pages/PracticeRoom.vue'),
  },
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
    path: '/prime-os/studio/qr/:project',
    name: 'QrCards',
    component: () => import('../pages/QrCards.vue'),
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
    path: '/prime-os/leave',
    name: 'Leave',
    component: () => import('../pages/Leave.vue'),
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
  // Accounts: its own department, with a page for each section (src/accounts.ts)
  {
    path: '/prime-os/accounts',
    component: () => import('../pages/accounts/AccountsLayout.vue'),
    children: [
      { path: '', name: 'Accounts', component: () => import('../pages/accounts/Overview.vue') },
      { path: 'payments', component: () => import('../pages/accounts/Payments.vue') },
      { path: 'petty-cash', component: () => import('../pages/accounts/PettyCash.vue') },
      { path: 'bank-reconciliation', component: () => import('../pages/accounts/BankReconciliation.vue') },
      { path: 'journal-entries', component: () => import('../pages/accounts/JournalEntries.vue') },
      { path: 'general-ledger', component: () => import('../pages/accounts/GeneralLedger.vue') },
      { path: 'chart-of-accounts', component: () => import('../pages/accounts/ChartOfAccounts.vue') },
      { path: 'trial-balance', component: () => import('../pages/accounts/TrialBalance.vue') },
      { path: 'profit-and-loss', component: () => import('../pages/accounts/ProfitAndLoss.vue') },
      { path: 'balance-sheet', component: () => import('../pages/accounts/BalanceSheet.vue') },
      { path: 'budgets', component: () => import('../pages/accounts/Budgets.vue') },
      { path: 'cash-flow', component: () => import('../pages/accounts/CashFlow.vue') },
      { path: 'customer-ageing', component: () => import('../pages/accounts/Ageing.vue'), props: { side: 'Customer' } },
      { path: 'supplier-ageing', component: () => import('../pages/accounts/Ageing.vue'), props: { side: 'Supplier' } },
      { path: 'statements', component: () => import('../pages/accounts/PartyStatement.vue') },
      { path: 'fixed-assets', component: () => import('../pages/accounts/FixedAssets.vue') },
      { path: 'tax-rates', component: () => import('../pages/accounts/TaxRates.vue') },
      { path: 'health-check', component: () => import('../pages/accounts/HealthCheck.vue') },
      { path: ':rest(.*)*', redirect: '/prime-os/accounts' },
    ],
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
    path: '/prime-os/not-in-plan/:page',
    name: 'NotInPlan',
    component: () => import('../pages/NotInPlan.vue'),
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
  if (to.name === 'BuyerHome' || to.name === 'BuyerBrochure' || to.name === 'ProjectPage' || to.name === 'OfferPage') return true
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
    // a screen the subscription does not include says so, at its own address
    if (to.name !== 'NotInPlan' && !planOpens(to.path)) {
      return { name: 'NotInPlan', params: { page: to.path.split('/')[2] }, replace: true }
    }
  }
  return true
})

export default router
