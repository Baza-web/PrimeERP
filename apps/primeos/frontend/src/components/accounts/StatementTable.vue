<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ledgerLink, money } from '../../accounts'

// A statement as ERPNext lays it out: headings, accounts, totals, one column for each period. An
// account opens its ledger for the same days; so does a line made of several accounts.
const props = defineProps<{ data: any; from?: string; to?: string }>()
const router = useRouter()
function open(r: any) {
  const account = r.account || (r.accounts.length ? JSON.stringify(r.accounts) : '')
  router.push(ledgerLink({ account, from: props.from, to: props.to }))
}
const can = (r: any) => !!r.account || r.accounts.length > 0
</script>

<template>
  <div class="po-card overflow-x-auto">
    <table class="acc-sheet po-keep-table">
      <thead>
        <tr>
          <th scope="col">Account</th>
          <th v-for="p in data.periods" :key="p.key" scope="col">{{ data.periods.length > 1 ? p.label : data.currency }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(r, i) in data.rows" :key="i" :class="{ 'acc-group': r.group || r.heading || r.profit, 'acc-total': r.total && !r.heading }">
          <td :style="{ paddingLeft: r.indent * 14 + 12 + 'px' }">
            <button v-if="can(r)" type="button" class="acc-open" @click="open(r)">{{ r.label }}</button>
            <span v-else>{{ r.label }}</span>
          </td>
          <td v-for="p in data.periods" :key="p.key" :class="{ 'acc-neg': r.values[p.key] < 0 }">{{ money(r.values[p.key]) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
