<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { company, ledgerLink, money, openEntry, sectionPath, short, today, useReport } from '../../accounts'
import FilterBar from '../../components/accounts/FilterBar.vue'
import ReportState from '../../components/accounts/ReportState.vue'
import SectionHead from '../../components/accounts/SectionHead.vue'

const router = useRouter()
const report = useReport('health.health', () => ({ company: company.value }))
const d = computed(() => report.data)
const LOOK: Record<string, { icon: string; tone: string; word: string }> = {
  good: { icon: 'lucide-circle-check', tone: '#047857', word: 'Good' },
  wait: { icon: 'lucide-clock', tone: '#b45309', word: 'Waiting' },
  bad: { icon: 'lucide-triangle-alert', tone: '#be123c', word: 'Wrong' },
}
// the server names each figure's place; the screen writes it as money
const text = (s: any) => s.text.replace(/\{(\d)\}/g, (_: string, i: string) => money(s.money?.[Number(i)]))
function open(r: any) {
  if (r.account) router.push(ledgerLink({ account: r.account }))
  else openEntry(r.voucher_type, r.voucher_no)
}
</script>

<template>
  <div>
    <SectionHead title="Health check" sub="Are the books sound, right now? Worked out when this page opens." print :on="today()">
      <button type="button" class="po-btn" :disabled="report.loading" @click="report.load()">Check again</button>
    </SectionHead>
    <FilterBar dates="none" />
    <ReportState :report="report">
      <div
        class="po-card mb-4 flex items-center gap-3 p-4 text-[15px] font-semibold"
        role="status"
        :style="{ color: d.wrong ? LOOK.bad.tone : d.waiting ? LOOK.wait.tone : LOOK.good.tone }"
      >
        <span :class="(d.wrong ? LOOK.bad : d.waiting ? LOOK.wait : LOOK.good).icon" class="size-6 shrink-0" aria-hidden="true" />
        {{
          d.wrong
            ? `${d.wrong} of ${d.checks.length} checks found something wrong.`
            : d.waiting
              ? `The books are right. ${d.waiting} of ${d.checks.length} checks have work waiting.`
              : `All ${d.checks.length} checks are good.`
        }}
      </div>
      <div class="po-card divide-y">
        <section v-for="c in d.checks" :key="c.title" class="p-4">
          <div class="flex items-start gap-3">
            <span :class="LOOK[c.state].icon" class="mt-0.5 size-5 shrink-0" :style="{ color: LOOK[c.state].tone }" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <h3 class="text-[14.5px] font-semibold" style="color: var(--po-ink)">
                {{ c.title }}<span class="sr-only">: {{ LOOK[c.state].word }}</span>
              </h3>
              <p class="text-[13.5px]" style="color: var(--po-muted)">{{ text(c.says) }}</p>
              <div v-if="c.rows.length" class="mt-2">
                <button v-for="(r, i) in c.rows" :key="i" type="button" class="acc-line" @click="open(r)">
                  <span class="min-w-0 flex-1">
                    <span class="block truncate font-semibold">{{ r.voucher_no || short(r.account) }}</span>
                    <span v-if="r.voucher_type" class="block truncate text-[12.5px]" style="color: var(--po-muted)">{{ [r.voucher_type, short(r.text)].filter(Boolean).join(' · ') }}</span>
                  </span>
                  <span class="font-semibold tabular-nums">{{ money(r.amount) }}</span>
                </button>
                <p v-if="c.more" class="px-2.5 text-[13px]" style="color: var(--po-muted)">and {{ c.more }} more</p>
              </div>
            </div>
            <router-link v-if="c.section && c.state !== 'good'" class="po-link acc-screen -my-2 inline-flex min-h-11 shrink-0 items-center" :to="sectionPath(c.section)">Open</router-link>
          </div>
        </section>
      </div>
    </ReportState>
  </div>
</template>
