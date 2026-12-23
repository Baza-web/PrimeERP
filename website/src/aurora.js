// The light in the sky: soft curtains drawn small and stretched, so it costs a phone almost nothing.
const VERT = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}'
const FRAG = `precision highp float;
uniform vec2 size;uniform float t,power,wide;uniform vec3 top,low;
float h1(float n){return fract(sin(n*127.1)*43758.5453);}
float n1(float x){float i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(h1(i),h1(i+1.),f);}
float h2(vec2 q){return fract(sin(dot(q,vec2(127.1,311.7)))*43758.5453);}
float n2(vec2 q){vec2 i=floor(q),f=fract(q);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1.,0.)),f.x),mix(h2(i+vec2(0.,1.)),h2(i+vec2(1.,1.)),f.x),f.y);}
vec3 curtain(vec2 q,float s,float base,vec3 foot,vec3 crown){
  float x=q.x+.22*sin(q.y*2.1+t*.09+s)+.12*n1(q.x*1.7+t*.05+s);
  float edge=base+.13*sin(x*1.6+t*.07+s*2.)+.1*(n1(x*2.3+s*5.+t*.04)-.5);
  float h=q.y-edge;
  float rays=.35+.65*n2(vec2(x*7.+s*9.,t*.16+s));
  rays*=.6+.4*n2(vec2(x*19.-t*.12,s*3.));
  float glow=smoothstep(-.12,.06,h)*exp(-max(h,0.)*3.1);
  return mix(foot,crown,smoothstep(0.,.42,h))*glow*rays;
}
void main(){
  vec2 uv=gl_FragCoord.xy/size;vec2 q=vec2(uv.x*wide,uv.y);
  vec3 c=mix(low,top,smoothstep(0.,.95,uv.y));
  vec3 mint=vec3(.36,.95,.76),sky=vec3(.42,.52,1.),lilac=vec3(.66,.47,1.),rose=vec3(1.,.55,.72);
  vec3 a=curtain(q,1.3,.44,mint,sky)+.8*curtain(q*vec2(.8,1.)+vec2(.7,0.),4.1,.58,mint,lilac)+.45*curtain(q*vec2(1.25,1.),7.7,.34,rose,lilac);
  c+=a*power;
  c+=(h2(gl_FragCoord.xy+fract(t))-.5)/140.;
  gl_FragColor=vec4(c,1.);
}`

export function aurora(canvas, { calm = false, power = 0.7, top = [0.02, 0.06, 0.12], low = [0.04, 0.14, 0.2] } = {}) {
  const gl = canvas.getContext('webgl', { alpha: false, antialias: false, depth: false, powerPreference: 'low-power' })
  if (!gl) return null
  const prog = gl.createProgram()
  for (const [kind, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
    const sh = gl.createShader(kind)
    gl.shaderSource(sh, src)
    gl.compileShader(sh)
    gl.attachShader(prog, sh)
  }
  gl.linkProgram(prog)
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null
  gl.useProgram(prog)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  gl.enableVertexAttribArray(0)
  gl.bindAttribLocation(prog, 0, 'p')
  gl.vertexAttribPointer(gl.getAttribLocation(prog, 'p'), 2, gl.FLOAT, false, 0, 0)
  const at = Object.fromEntries(['size', 't', 'power', 'wide', 'top', 'low'].map((k) => [k, gl.getUniformLocation(prog, k)]))
  const now = { power, top, low }
  let clock = 40
  let last = 0
  let seen = true
  let running = false
  function draw() {
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform2f(at.size, canvas.width, canvas.height)
    gl.uniform1f(at.wide, Math.max(0.75, canvas.width / canvas.height))
    gl.uniform1f(at.t, clock)
    gl.uniform1f(at.power, now.power)
    gl.uniform3fv(at.top, now.top)
    gl.uniform3fv(at.low, now.low)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
  function frame(ms) {
    if (!running) return
    if (ms - last > 30) {
      clock += Math.min(0.1, (ms - last) / 1000)
      last = ms
      draw()
    }
    requestAnimationFrame(frame)
  }
  const go = () => {
    if (calm || running || !seen || document.hidden) return
    running = true
    last = performance.now()
    requestAnimationFrame(frame)
  }
  function fit() {
    const r = canvas.getBoundingClientRect()
    const wide = Math.min(420, Math.max(160, Math.round(r.width / 3)))
    canvas.width = wide
    canvas.height = Math.max(60, Math.round((wide * r.height) / Math.max(1, r.width)))
    draw()
  }
  addEventListener('resize', fit)
  new IntersectionObserver(([e]) => {
    seen = e.isIntersecting
    if (seen) go()
    else running = false
  }).observe(canvas)
  document.addEventListener('visibilitychange', () => (document.hidden ? (running = false) : go()))
  fit()
  go()
  return {
    set(v) {
      Object.assign(now, v)
      if (!running) draw()
    },
  }
}
