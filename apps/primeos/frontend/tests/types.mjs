// Type check of our own screens: `npm run types`.
// tsconfig.json itself lists no files, so `vue-tsc -p .` checks nothing and always passes; this asks for
// the app's own config. Left out: the library's own files, and values frappe-ui's `call` and resources
// return, which it types as unknown. A name that does not exist, or a wrong prop, fails.
import { spawnSync } from 'node:child_process'

const { stdout, stderr, error } = spawnSync('npx', ['vue-tsc', '--noEmit', '--pretty', 'false', '-p', 'tsconfig.app.json'], { encoding: 'utf8', maxBuffer: 1 << 26 })
if (error || (!stdout && stderr)) {
  console.error(error || stderr)
  process.exit(1)
}
const lines = stdout.split('\n').filter((l) => /error TS\d+/.test(l))
// the library's files always give some: none at all means nothing was checked
if (!lines.length) {
  console.error('The check read no files.')
  process.exit(1)
}
const untyped = /TS18046|TS2571|unknown|on type '\{\}'|Type '\{\}' is not/
const ours = lines.filter((l) => l.startsWith('src/') && !untyped.test(l))
if (ours.length) {
  console.error(ours.join('\n'))
  process.exit(1)
}
console.log('types: all checks passed')
