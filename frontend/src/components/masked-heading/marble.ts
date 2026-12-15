/**
 * Generated texture shown through the hero heading (no photo needed): SVG fractal noise,
 * warped into swirls and mapped onto a light-to-mid rose ramp. The heading's tint and
 * spotlight then recolour and light it, like the React Bits tinted demo.
 */
const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">
<filter id="m" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">
<feTurbulence type="fractalNoise" baseFrequency="0.0022 0.0055" numOctaves="4" seed="11" result="warp"/>
<feTurbulence type="turbulence" baseFrequency="0.004 0.011" numOctaves="3" seed="4" result="base"/>
<feDisplacementMap in="base" in2="warp" scale="260" xChannelSelector="R" yChannelSelector="G" result="swirl"/>
<feColorMatrix in="swirl" type="matrix" values="0 0 0 1.4 0  0 0 0 1.4 0  0 0 0 1.4 0  0 0 0 0 1"/>
<feComponentTransfer>
<feFuncR type="table" tableValues="0.55 0.80 0.93 0.99 1.00"/>
<feFuncG type="table" tableValues="0.26 0.44 0.71 0.84 0.95"/>
<feFuncB type="table" tableValues="0.35 0.53 0.76 0.86 0.89"/>
</feComponentTransfer>
</filter>
<rect width="1600" height="900" filter="url(#m)"/>
</svg>`

export const MARBLE_SRC = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
