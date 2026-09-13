import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame, useLoader } from "@react-three/fiber";
import { PALETTES, sampleColor } from "@/lib/palette";
import { WORLD } from "@/components/three/OceanScene";
import { sunHeight } from "@/lib/timeOfDay";

const WATER_NORMALS_URL = "https://threejs.org/examples/textures/waternormals.jpg";
const EXTEND = 1;

function buildTexture(data, nx, ny, palette, min, max) {
  const buf = new Uint8Array(nx * ny * 4);
  const range = max - min || 1;
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const v = data[j][i];
      const idx = (j * nx + i) * 4;
      if (isNaN(v) || v === null) {
        buf[idx] = 0;
        buf[idx + 1] = 0;
        buf[idx + 2] = 0;
        buf[idx + 3] = 0; // transparent
        continue;
      }
      const t = (v - min) / range;
      const [r, g, b] = sampleColor(t, palette);
      buf[idx] = r;
      buf[idx + 1] = g;
      buf[idx + 2] = b;
      buf[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(buf, nx, ny, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Single-mesh hyperrealistic surface with a custom shader:
 *   - Blue base color (function of sun height) — always
 *   - SST/data tint blended into the domain region with a smooth radial fade
 *     so there is no hard "patch cutoff"; the temperature colouring feels
 *     like a natural extension of the water
 *   - Multi-octave animated waves via vertex displacement
 *   - Tiled scrolling water normals baked into a normal-aware directional
 *     shading term inside the fragment shader
 */
export default function SurfaceWater({ surface, state, day, timeMode }) {
  const meshRef = useRef();
  const matRef = useRef();
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;

  const avgSurfaceColor = useMemo(() => {
    let sum = 0;
    let count = 0;
    for (let j = 0; j < surface.ny; j++) {
      for (let i = 0; i < surface.nx; i++) {
        const v = surface.data[j][i];
        if (!isNaN(v) && v !== null) {
          sum += v;
          count++;
        }
      }
    }
    const range = surface.var === "sst"
      ? [state.colorMin, state.colorMax]
      : [surface.min, surface.max];
      
    const avgTemp = count > 0 ? sum / count : range[0];
    let t = (avgTemp - range[0]) / (range[1] - range[0] || 1);
    const [r, g, b] = sampleColor(t, palette);
    return new THREE.Color(`rgb(${r},${g},${b})`);
  }, [surface, palette, state.colorMin, state.colorMax]);

  const waterNormals = useLoader(THREE.TextureLoader, WATER_NORMALS_URL);
  useMemo(() => {
    waterNormals.wrapS = waterNormals.wrapT = THREE.RepeatWrapping;
    // Lowered repeat from (28, 14) to (4, 2) to make the normal map texture HUGE (zoomed-in slice look)
    waterNormals.repeat.set(4, 2);
    return null;
  }, [waterNormals]);

  const dataW = WORLD.x1 - WORLD.x0;
  const dataH = Math.abs(WORLD.z1 - WORLD.z0);
  const planeW = dataW * EXTEND;
  const planeH = dataH * EXTEND;

  const geo = useMemo(() => {
    const g = new THREE.PlaneGeometry(planeW, planeH, 220, 110);
    return g;
  }, [planeW, planeH]);

  const uniforms = useMemo(() => ({
    uTime: { value: 0 },
    uNormalMap: { value: waterNormals },
    uBaseColor: { value: new THREE.Color("#146aa5") },
    uSunHeight: { value: 0.9 },
    uPlaneW: { value: planeW },
    uPlaneH: { value: planeH },
    uDataW: { value: dataW },
    uDataH: { value: dataH },
    uOverlay: { value: state.showSurface ? 0.85 : 0.0 },
  uAlpha: { value: 0.92 },
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), []);

  // The uniforms above are mutated in useFrame; there is nothing to memoise.

  useFrame((s) => {
    if (!meshRef.current) return;
    const t = s.clock.elapsedTime;
    uniforms.uTime.value = t;
    const sun = sunHeight(day || 0);
    uniforms.uSunHeight.value = sun;
    uniforms.uBaseColor.value.copy(avgSurfaceColor).multiplyScalar(0.4 + 0.6 * Math.pow(Math.max(0, sun), 0.7));
    uniforms.uOverlay.value = state.showSurface ? 0.85 : 0.0;
    // Slightly translucent when you are below it, so the surface does not
    // cap the stack you are trying to look into.
    uniforms.uAlpha.value = state.depthIndex === 0 ? 0.95 : 0.62;

    // Displace vertices (fluid waves) - Reverted to smooth, realistic levels
    const pos = meshRef.current.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      const swell = Math.sin(x * 0.09 + t * 0.42) * 0.30 + Math.cos(y * 0.12 + t * 0.33) * 0.22;
      const chop = Math.sin(x * 0.34 + y * 0.26 + t * 1.15) * 0.10;
      const micro = Math.sin(x * 1.05 + y * 0.87 + t * 2.4) * 0.04;
      pos.setZ(i, swell + chop + micro);
    }
    pos.needsUpdate = true;
    meshRef.current.geometry.computeVertexNormals();
    waterNormals.offset.x = (t * 0.011) % 1;
    waterNormals.offset.y = (t * 0.008) % 1;
  });

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      uniforms,
      transparent: true,
      /* Without this the water writes the depth buffer, and since it is drawn
       * before the stack every sheet behind it fails the depth test and is
       * simply not rendered. That is why the 0 m layer appeared to have no
       * colour: it was not being drawn at all, and what showed through the
       * gaps was the water's own foam. A transparent surface must not occlude
       * what is meant to be visible through it. */
      depthWrite: false,
      side: THREE.DoubleSide,
      vertexShader: /* glsl */ `
        varying vec3 vLocalPos;
        varying vec3 vNormal;
        varying vec2 vNormalUv;
        varying float vElev;
        void main() {
          vLocalPos = position;
          vNormal = normalMatrix * normal;
          vNormalUv = uv * 8.0;
          vElev = position.z;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        precision highp float;
        varying vec3 vLocalPos;
        varying vec3 vNormal;
        varying vec2 vNormalUv;
        varying float vElev;

        uniform sampler2D uNormalMap;
        uniform vec3 uBaseColor;
        uniform float uSunHeight;
        uniform float uAlpha;
        uniform float uPlaneW;
        uniform float uPlaneH;
        uniform float uDataW;
        uniform float uDataH;
        uniform float uOverlay;
        uniform float uTime;

        void main() {
          // Remap local position to data-domain UV (data-domain centered)
          vec2 dataUv = vec2(0.5) + vec2(vLocalPos.x / uDataW, vLocalPos.y / uDataH);
          // Fetch normal from tiling normal-map
          vec3 nrm = texture2D(uNormalMap, vNormalUv).rgb * 2.0 - 1.0;
          nrm = normalize(nrm * vec3(0.4, 0.4, 1.0));

          /* Directional shading, as a *modulation* rather than a multiplier.
           *
           * This was max(dot(nrm, sunDir), 0.15) applied straight to the
           * colour, so wherever the tangent-space normal pointed away the
           * surface went to 15% brightness - near black. That was invisible
           * while the mesh was 55% transparent over a pale sky and became the
           * whole surface once it carried the 0 m temperature at full opacity.
           * A data surface must not have its value darkened out of legibility
           * by decorative lighting. */
          vec3 sunDir = normalize(vec3(0.4, 1.0, 0.5));
          float diff = 0.82 + 0.18 * max(dot(nrm, sunDir), 0.0);

          /* Base water colour.
           *
           * This was base = uBaseColor, and uBaseColor is the *temperature*
           * palette sampled at the mean SST - around 28 degC in this basin, so
           * red. Shaded and specular-lit, that came out a flat grey-mauve
           * sheet that read as glossy plastic rather than sea. The water is
           * water-coloured now, with the SST only tinting it. */
          /* The surface carries the 0 m temperature, on the same thermal ramp
           * and the same COLOR RANGE as every sheet below it, so the top of
           * the stack is continuous with the rest of it.
           *
           * The swell supplies relief, not colour: crests read lighter and
           * troughs darker and slightly bluer, the way water does. Colouring
           * the sea by its own blue instead - which is what this did - left
           * the surface disagreeing with the layer it represents. */
          float crest  = smoothstep(-0.28, 0.34, vElev);
          float relief = mix(0.74, 1.16, crest);
          vec3 base = uBaseColor * relief;
          base = mix(base * vec3(0.62, 0.80, 1.00), base, crest);

          // Overlay: SST tint blended in with smooth radial fade (Removed per user request)
          /* 
          float insideX = 1.0 - smoothstep(0.9, 1.0, abs(dataUv.x - 0.5) * 2.0);
          float insideY = 1.0 - smoothstep(0.9, 1.0, abs(dataUv.y - 0.5) * 2.0);
          float inside = insideX * insideY;
          if (inside > 0.0) {
            vec3 sst = texture2D(uDataMap, clamp(dataUv, 0.0, 1.0)).rgb;
            base = mix(base, sst, inside * uOverlay);
          }
          */

          // Specular highlight from physical normals
          float spec = pow(max(dot(reflect(-sunDir, nrm), vec3(0.0, 0.0, 1.0)), 0.0), 32.0);
          vec3 color = base * diff + vec3(1.0) * spec * (0.08 + uSunHeight * 0.14);

          // Simulate depth of water color
          color = mix(color, uBaseColor * 0.65, 0.15);

          /* Caustics, as three drifting wave trains that interfere.
           *
           * This was sin(u*80)*sin(v*80), which is not a caustic - it is a
           * separable product, so its maxima land on a fixed rectangular
           * lattice and the ocean was covered in a grid of identical dots.
           * Three trains at incommensurate angles never repeat. */
          vec2 cw = dataUv * 26.0;
          float c1 = sin(cw.x * 1.00 + cw.y * 0.37 + uTime * 0.9);
          float c2 = sin(cw.x * -0.62 + cw.y * 1.11 - uTime * 0.7);
          float c3 = sin(cw.x * 0.48 + cw.y * -0.83 + uTime * 1.3);
          float caustic = pow(max(0.0, (c1 + c2 + c3) * 0.333 + 0.45), 4.0) * 0.10;

          // Foam on the crests, so the swell reads as waves rather than gloss.
          float foam  = smoothstep(0.28, 0.44, vElev) * 0.10;
          float shine = smoothstep(0.10, 0.28, vElev) * 0.09;

          gl_FragColor = vec4(color + shine + caustic + foam, uAlpha);
        }
      `,
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <mesh
      ref={meshRef}
      geometry={geo}
      rotation={[-Math.PI / 2, 0, 0]}
      /* Exactly on 0 m. This mesh *is* the 0 m level - the sea surface and the
       * shallowest reconstructed layer are the same quantity - so the stack
       * does not draw a separate sheet there. Floating it above at y = 0.7
       * made two surfaces for one depth, and they visibly disagreed. */
      position={[WORLD.x1 / 2, 0, WORLD.z1 / 2]}
      renderOrder={3000}
    >
      <primitive ref={matRef} object={material} attach="material" />
    </mesh>
  );
}
