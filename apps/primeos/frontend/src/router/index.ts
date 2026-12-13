import { createRouter, createWebHistory } from 'vue-router'
import { fetchSession, isLoggedIn, session } from '../session'

const routes = [
  {
    path: '/prime-os/login',
    name: 'Login',
    component: () => import('../pages/Login.vue'),
  },
  {
    path: '/prime-os',
    name: 'Dashboard',
    component: () => import('../pages/Dashboard.vue'),
  },
  {
    path: '/prime-os/land-parcels',
    name: 'LandParcels',
    component: () => import('../pages/LandParcels.vue'),
  },
  {
    path: '/prime-os/properties',
    name: 'Properties',
    component: () => import('../pages/Properties.vue'),
  },
  {
    path: '/prime-os/sales-pipeline',
    name: 'SalesPipeline',
    component: () => import('../pages/SalesPipeline.vue'),
  },
  {
    path: '/prime-os/collections',
    name: 'Collections',
    component: () => import('../pages/Collections.vue'),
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
  return true
})

export default router
