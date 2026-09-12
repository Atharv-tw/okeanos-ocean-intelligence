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
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), []);

  // Update uniforms when state changes
  useMemo(() => {
    // uniform update logic handled in useFrame
  }, [uniforms]);

  useFrame((s) => {
    if (!meshRef.current) return;
    const t = s.clock.elapsedTime;
    uniforms.uTime.value = t;
    const sun = sunHeight(day || 0);
    uniforms.uSunHeight.value = sun;
    uniforms.uBaseColor.value.copy(avgSurfaceColor).multiplyScalar(0.4 + 0.6 * Math.pow(Math.max(0, sun), 0.7));
    uniforms.uOverlay.value = state.showSurface ? 0.85 : 0.0;

    // Displace vertices (fluid waves) - Reverted to smooth, realistic levels
    const pos = meshRef.current.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      const swell = Math.sin(x * 0.08 + t * 0.4) * 0.42 + Math.cos(y * 0.1 + t * 0.35) * 0.32;
      const chop = Math.sin(x * 0.35 + y * 0.28 + t * 1.2) * 0.11;
      const micro = Math.sin(x * 1.1 + y * 0.9 + t * 2.5) * 0.03;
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

          // Directional shading (sun from above)
          vec3 sunDir = normalize(vec3(0.4, 1.0, 0.5));
          float diff = max(dot(nrm, sunDir), 0.15);

          // Base blue water
          vec3 base = uBaseColor;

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
          vec3 color = base * diff + vec3(1.0) * spec * (0.15 + uSunHeight * 0.25);

          // Simulate depth of water color
          color = mix(color, uBaseColor * 0.65, 0.15);

          // Restore procedural caustics and crest shine from original branch
          float caustic = pow(max(0.0, sin(dataUv.x*80.0+uTime)*sin(dataUv.y*80.0-uTime*0.7)), 6.0)*0.15;
          float shine = smoothstep(0.15,0.4,vElev)*0.3;

          gl_FragColor = vec4(color + shine + caustic, 0.55);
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
      position={[WORLD.x1 / 2, 0.7, WORLD.z1 / 2]}
    >
      <primitive ref={matRef} object={material} attach="material" />
    </mesh>
  );
}
