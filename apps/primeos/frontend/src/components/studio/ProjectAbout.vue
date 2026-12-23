<script setup lang="ts">
// One part of what is said about a project: who builds it and where it stands, what it offers, or what
// it is made of.
import { computed } from 'vue'
import SiteMap, { type SiteMark } from './SiteMap.vue'
import { paragraphs, sectionsOf, siteUrl, type Profile } from './profile'

const props = defineProps<{
  profile: Profile
  part: 'about' | 'amenities' | 'specification'
  site?: { url: string; title: string; hotspots?: unknown[]; ai_generated?: boolean } | null
}>()
const facts = computed(() => sectionsOf(props.profile, 'Facts'))
const team = computed(() => sectionsOf(props.profile, 'Team'))
const lists = computed(() => sectionsOf(props.profile, props.part === 'amenities' ? 'Amenities' : 'Specification'))
const marks = computed(() => ((props.site?.hotspots || []) as SiteMark[]).filter((m) => typeof m.number === 'number' && m.label))
</script>

<template>
  <div class="po-about">
    <template v-if="part === 'about'">
      <p v-if="profile.tagline" class="po-about-tag">{{ profile.tagline }}</p>
      <p v-for="(p, i) in paragraphs(profile.about)" :key="`a${i}`" class="po-about-text">{{ p }}</p>
      <template v-if="profile.location">
        <h3>The place</h3>
        <p v-for="(p, i) in paragraphs(profile.location)" :key="`l${i}`" class="po-about-text">{{ p }}</p>
      </template>
      <template v-for="s in facts" :key="s.name">
        <h3>{{ s.name || 'In figures' }}</h3>
        <dl class="po-about-facts">
          <div v-for="(l, i) in s.lines" :key="i"><dt>{{ l.detail }}</dt><dd>{{ l.title }}</dd></div>
        </dl>
      </template>
      <template v-if="team.length || profile.developer">
        <h3>The people behind it</h3>
        <dl class="po-about-team">
          <div v-if="profile.developer"><dt>Developer</dt><dd>{{ profile.developer }}</dd></div>
          <div v-for="(l, i) in team.flatMap((s) => s.lines)" :key="i"><dt>{{ l.section }}</dt><dd>{{ l.title }}<small v-if="l.detail">{{ l.detail }}</small></dd></div>
        </dl>
      </template>
      <p v-if="profile.address || profile.phone || profile.website" class="po-about-reach">
        <span v-if="profile.address">{{ profile.address }}</span>
        <a v-if="profile.phone" :href="`tel:${profile.phone.replace(/[^+\d]/g, '')}`">{{ profile.phone }}</a>
        <a v-if="profile.website" :href="siteUrl(profile.website)" target="_blank" rel="noopener">{{ profile.website }}</a>
      </p>
    </template>
    <template v-else>
      <SiteMap v-if="part === 'amenities' && site && marks.length" :src="site.url" :title="site.title" :marks="marks" :ai="site.ai_generated" />
      <div class="po-about-lists">
        <section v-for="s in lists" :key="s.name">
          <h3>{{ s.name }}</h3>
          <ul v-if="part === 'amenities'">
            <li v-for="(l, i) in s.lines" :key="i">{{ l.title }}<small v-if="l.detail">{{ l.detail }}</small></li>
          </ul>
          <dl v-else>
            <div v-for="(l, i) in s.lines" :key="i"><dt>{{ l.title }}</dt><dd>{{ l.detail }}</dd></div>
          </dl>
        </section>
      </div>
    </template>
  </div>
</template>
