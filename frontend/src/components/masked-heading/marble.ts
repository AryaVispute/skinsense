/**
 * Generated texture for the hero heading: SVG fractal noise, warped and mapped onto
 * the rose scale (rose-900 -> rose-400), so it reads like swirled cream. No photo needed,
 * and the darkest step keeps the letters legible on white.
 */
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">
<filter id="m" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency="0.0022 0.0055" numOctaves="4" seed="11" result="warp"/>
<feTurbulence type="turbulence" baseFrequency="0.004 0.011" numOctaves="3" seed="4" result="base"/>
<feDisplacementMap in="base" in2="warp" scale="260" xChannelSelector="R" yChannelSelector="G" result="swirl"/>
<feColorMatrix in="swirl" type="matrix" values="0 0 0 1.4 0  0 0 0 1.4 0  0 0 0 1.4 0  0 0 0 0 1"/>
<feComponentTransfer>
<feFuncR type="table" tableValues="0.33 0.44 0.66 0.80 0.87"/>
<feFuncG type="table" tableValues="0.11 0.18 0.34 0.44 0.57"/>
<feFuncB type="table" tableValues="0.19 0.27 0.43 0.53 0.64"/>
</feComponentTransfer>
</filter>
<rect width="1600" height="900" filter="url(#m)"/>
</svg>`

export const MARBLE_SRC = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
