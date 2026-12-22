import { content as frappeUIContent } from 'frappe-ui/tailwind'
import preset from 'frappe-ui/tailwind'

/** @type {import('tailwindcss').Config} */
export default {
  presets: [preset],
  // Tailwind v3 doesn't merge `content` from a preset — frappe-ui's own
  // component source has to be listed here too, or classes used only inside
  // frappe-ui's precompiled components get purged. See frappe-ui/tailwind/content.js.
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}', ...frappeUIContent],
  theme: {
    extend: {
      // The preset's radius scale is numeric (rounded-4); these are the named steps the pages use.
      borderRadius: { sm: '4px', DEFAULT: '8px', md: '8px', lg: '10px', xl: '12px', '2xl': '16px' },
      // frappe-ui's preset replaces Tailwind's palette and has no indigo or emerald;
      // PRIME OS uses both as brand colours (see src/index.css).
      colors: {
        indigo: {
          50: '#eef2ff', 100: '#e0e7ff', 200: '#c7d2fe', 300: '#a5b4fc', 400: '#818cf8',
          500: '#6366f1', 600: '#4f46e5', 700: '#4338ca', 800: '#3730a3', 900: '#312e81',
        },
        emerald: {
          50: '#ecfdf5', 100: '#d1fae5', 200: '#a7f3d0', 300: '#6ee7b7', 400: '#34d399',
          500: '#10b981', 600: '#059669', 700: '#047857', 800: '#065f46', 900: '#064e3b',
        },
      },
    },
  },
}
