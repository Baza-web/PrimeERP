import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import frappeui from 'frappe-ui/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    frappeui({
      // Served at /prime-os on the site, alongside the existing Frappe Desk —
      // this is a new, separate custom UI, not (yet) a replacement for /app.
      frontendRoute: '/prime-os',
      frappeTypes: {
        // Keyed by the doctype folder's name (snake_case), not its Title Case
        // display name — the generator looks up apps/primeos/.../doctype/<this>/.
        input: {
          primeos: [
            'payment_plan_template',
            'sale_payment_plan',
            'property_unit',
            'land_parcel',
            'landowner',
            'unit_type',
            'site_visit',
            'property_quotation',
            'reservation',
            'sales_agreement',
            'sales_agent',
            'commission_entry',
            'sales_target',
            'discount_approval_threshold',
          ],
        },
      },
    }),
    vue(),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // The dev server is reached as http://primeos.localhost:<port>/... so the
    // frappeui proxy can route each request to the matching site by Host header.
    allowedHosts: ['primeos.localhost'],
  },
})
