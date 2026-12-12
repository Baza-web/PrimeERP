import { content as frappeUIContent } from 'frappe-ui/tailwind'
import preset from 'frappe-ui/tailwind'

/** @type {import('tailwindcss').Config} */
export default {
  presets: [preset],
  // Tailwind v3 doesn't merge `content` from a preset — frappe-ui's own
  // component source has to be listed here too, or classes used only inside
  // frappe-ui's precompiled components get purged. See frappe-ui/tailwind/content.js.
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}', ...frappeUIContent],
}
