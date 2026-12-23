<script setup lang="ts">
import { computed, ref } from 'vue'
import { money } from '../../accounts'

// Income beside expense for each month, on one scale. The profit is written under the month: it is
// the difference between the two bars, not a third thing to draw.
const props = defineProps<{ months: { month: string; income: number; expense: number; profit: number }[]; currency: string }>()
const H = 168
const top = computed(() => {
  const most = Math.max(1, ...props.months.flatMap((m) => [m.income, m.expense]))
  const step = 10 ** Math.floor(Math.log10(most))
  return Math.ceil(most / step) * step
})
const tall = (v: number) => Math.max(0, (v / top.value) * H)
const compact = (v: number) => new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(v)
const name = (m: string) => new Date(m + '-01T00:00:00').toLocaleDateString('en-GB', { month: 'short' })
const at = ref(-1)
</script>

<template>
  <div>
    <div class="mb-6 flex flex-wrap gap-4 text-[13px]" style="color: var(--po-ink-2)">
      <span class="flex items-center gap-2"><i class="size-3 rounded-sm" style="background: #4f46e5" />Income</span>
      <span class="flex items-center gap-2"><i class="size-3 rounded-sm" style="background: #d97706" />Expense</span>
      <span class="ml-auto text-xs" style="color: var(--po-muted)">{{ currency }}, profit under each month</span>
    </div>
    <div class="relative">
      <div
        v-for="part in [1, 0.5, 0]"
        :key="part"
        class="absolute inset-x-0 flex items-end border-b"
        :style="{ top: H * (1 - part) + 'px', height: '0', borderColor: '#e6e8f2' }"
      >
        <span class="text-[11px]" style="color: var(--po-muted); transform: translateY(-2px)">{{
          part ? compact(top * part) : ''
        }}</span>
      </div>
      <div class="relative ml-9 grid" :style="{ gridTemplateColumns: `repeat(${months.length}, minmax(0, 1fr))` }">
        <div
          v-for="(m, i) in months"
          :key="m.month"
          class="relative rounded-lg text-center outline-offset-2"
          :class="{ 'bg-indigo-50/60': at === i }"
          tabindex="0"
          role="img"
          :aria-label="`${name(m.month)}: income ${money(m.income)}, expense ${money(m.expense)}, profit ${money(m.profit)}`"
          @mouseenter="at = i"
          @mouseleave="at = -1"
          @focus="at = i"
          @blur="at = -1"
        >
          <div class="flex items-end justify-center gap-[2px]" :style="{ height: H + 'px' }">
            <i class="w-[34%] max-w-6 rounded-t" :style="{ height: tall(m.income) + 'px', background: '#4f46e5' }" />
            <i class="w-[34%] max-w-6 rounded-t" :style="{ height: tall(m.expense) + 'px', background: '#d97706' }" />
          </div>
          <div class="pt-2 text-xs font-semibold" style="color: var(--po-ink-2)">{{ name(m.month) }}</div>
          <div class="text-[11px] tabular-nums" :class="{ 'acc-neg': m.profit < 0 }" :style="m.profit < 0 ? '' : 'color: var(--po-muted)'">
            {{ m.income || m.expense ? compact(m.profit) : '–' }}
          </div>
          <div
            v-if="at === i"
            class="pointer-events-none absolute top-0 z-10 w-44 rounded-xl border bg-white p-3 text-left text-xs shadow-lg"
            :class="i > months.length / 2 ? 'right-full mr-1' : 'left-full ml-1'"
            style="border-color: var(--po-line); color: var(--po-ink-2)"
          >
            <div class="mb-1 font-semibold">{{ name(m.month) }} {{ m.month.slice(0, 4) }}</div>
            <div class="flex justify-between"><span>Income</span><b class="tabular-nums">{{ money(m.income, 0) }}</b></div>
            <div class="flex justify-between"><span>Expense</span><b class="tabular-nums">{{ money(m.expense, 0) }}</b></div>
            <div class="flex justify-between"><span>Profit</span><b class="tabular-nums">{{ money(m.profit, 0) }}</b></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
