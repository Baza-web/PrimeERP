<script setup lang="ts">
// A project's construction timeline: overall progress, then each stage with how far it has got
// and when it finished or is due. Shared by the Studio (dark stage) and the Projects screen.
import { computed } from 'vue'

export interface Milestone {
  name: string
  title: string
  sequence: number
  status: string
  percent: number
  weight: number | null
  target_date: string | null
  completed_on: string | null
  overdue: boolean
}
export interface Timeline {
  milestones: Milestone[]
  percent_complete: number | null
  weighted: boolean
  completed: number
  current: string | null
  finished?: boolean
  expected_completion: string | null
  overdue: number
  is_sample_data: boolean
}

const props = withDefaults(defineProps<{ timeline: Timeline | null | undefined; dark?: boolean; compact?: boolean }>(), {
  dark: false,
  compact: false,
})

function date(value: string | null, withDay = true) {
  if (!value) return ''
  const d = new Date(`${value}T00:00:00`)
  return d.toLocaleDateString(undefined, withDay ? { day: 'numeric', month: 'short', year: 'numeric' } : { month: 'long', year: 'numeric' })
}

// never round up to 100% while a stage is still open
const overall = computed(() => Math.floor(props.timeline?.percent_complete ?? 0))

function state(m: Milestone) {
  if (m.status === 'Completed') return 'done'
  if (m.overdue || m.status === 'Delayed') return 'late'
  if (m.status === 'In Progress' || m.percent > 0) return 'active'
  return 'next'
}

function when(m: Milestone) {
  if (m.status === 'Completed') {
    if (!m.completed_on) return 'Completed'
    const late = m.target_date && m.completed_on > m.target_date
    return `Completed ${date(m.completed_on)}${late ? ' (after target)' : ''}`
  }
  if (!m.target_date) return 'No target date yet'
  return m.overdue ? `Overdue since ${date(m.target_date)}` : `Due ${date(m.target_date)}`
}
</script>

<template>
  <div class="po-timeline" :class="{ 'po-timeline-dark': dark, 'po-timeline-compact': compact }">
    <div v-if="!timeline || !timeline.milestones.length" class="po-timeline-empty">
      <span class="lucide-milestone size-8 opacity-60" aria-hidden="true" />
      <p>No construction milestones yet. Add them under Construction and progress shows here.</p>
    </div>
    <template v-else>
      <div class="po-timeline-head">
        <div
          class="po-timeline-ring"
          role="img"
          :aria-label="`${overall}% built`"
          :style="{ '--po-ring': `${overall * 3.6}deg` }"
        >
          <span><strong>{{ overall }}%</strong>built</span>
        </div>
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <span class="po-timeline-title">Construction progress</span>
            <span v-if="timeline.is_sample_data" class="po-sample-tag">Sample data</span>
          </div>
          <p class="po-timeline-sub">
            {{ timeline.completed }} of {{ timeline.milestones.length }} stages complete
            <template v-if="timeline.expected_completion && timeline.finished"> · completed {{ date(timeline.expected_completion, false) }}</template>
            <template v-else-if="timeline.expected_completion"> · completion expected {{ date(timeline.expected_completion, false) }}</template>
          </p>
          <div class="po-timeline-bar" aria-hidden="true">
            <span :style="{ width: `${overall}%` }" />
          </div>
          <p v-if="timeline.overdue" class="po-timeline-warn">
            <span class="lucide-alert-triangle size-3.5" aria-hidden="true" />
            {{ timeline.overdue }} stage{{ timeline.overdue > 1 ? 's' : '' }} past the target date
          </p>
        </div>
      </div>

      <ol class="po-timeline-list" aria-label="Construction stages">
        <li
          v-for="m in timeline.milestones"
          :key="m.name"
          class="po-timeline-step"
          :class="`po-step-${state(m)}`"
          :aria-current="m.name === timeline.current ? 'step' : undefined"
        >
          <span class="po-step-dot" aria-hidden="true">
            <span v-if="state(m) === 'done'" class="lucide-check size-3.5" />
            <span v-else-if="state(m) === 'late'" class="lucide-clock size-3.5" />
          </span>
          <div class="min-w-0 flex-1">
            <div class="flex items-baseline justify-between gap-3">
              <span class="po-step-title">{{ m.title }}</span>
              <span class="po-step-pct">{{ Math.floor(m.percent) }}%</span>
            </div>
            <div class="po-step-bar" role="progressbar" :aria-valuenow="Math.floor(m.percent)" aria-valuemin="0" aria-valuemax="100" :aria-label="`${m.title} progress`">
              <span :style="{ width: `${m.percent}%` }" />
            </div>
            <div class="po-step-when">
              {{ when(m) }}<template v-if="m.weight && timeline.weighted"> · {{ Math.round(m.weight) }}% of the project</template>
            </div>
          </div>
        </li>
      </ol>
    </template>
  </div>
</template>
