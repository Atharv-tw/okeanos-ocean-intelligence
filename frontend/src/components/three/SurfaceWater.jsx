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

  const dataTex = useMemo(() => {
    const range = surface.var === "sst"
      ? [state.colorMin, state.colorMax]
      : [surface.min, surface.max];
    return buildTexture(surface.data, surface.nx, surface.ny, palette, range[0], range[1]);
  }, [surface, palette, state.colorMin, state.colorMax]);

  const waterNormals = useLoader(THREE.TextureLoader, WATER_NORMALS_URL);
  useMemo(() => {
    waterNormals.wrapS = waterNormals.wrapT = THREE.RepeatWrapping;
    waterNormals.repeat.set(28, 14); // Reverted back to high-res ocean ripples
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
    uDataMap: { value: dataTex },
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

  // Update uniforms when data/state change
  useMemo(() => {
    uniforms.uDataMap.value = dataTex;
  }, [dataTex, uniforms]);

  useFrame((s) => {
    if (!meshRef.current) return;
    const t = s.clock.elapsedTime;
    uniforms.uTime.value = t;
    const sun = sunHeight(day || 0);
    uniforms.uSunHeight.value = sun;
    uniforms.uBaseColor.value.lerpColors(
      new THREE.Color("#03142a"),
      new THREE.Color("#146aa5"),
      Math.pow(Math.max(0, sun), 0.7),
    );
    uniforms.uOverlay.value = state.showSurface ? 0.85 : 0.0;

    // Displace vertices on GPU instead of CPU for massive performance gain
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
        uniform float uTime;

        // Gerstner Wave implementation (sharp peaks, flat troughs like FFT oceans)
        vec3 gerstnerWave(vec2 pos, vec2 dir, float steepness, float wavelength, float speed, float time, inout vec3 tangent, inout vec3 binormal) {
            float k = 2.0 * 3.14159 / wavelength;
            float c = sqrt(9.81 / k);
            vec2 d = normalize(dir);
            float f = k * (dot(d, pos) - c * time * speed);
            float a = steepness / k;
            
            float wa = k * a;
            float S = sin(f);
            float C = cos(f);
            
            tangent.x -= d.x * d.x * wa * S;
            tangent.y -= d.x * d.y * wa * S;
            tangent.z += d.x * wa * C;
            
            binormal.x -= d.x * d.y * wa * S;
            binormal.y -= d.y * d.y * wa * S;
            binormal.z += d.y * wa * C;
            
            return vec3(
                d.x * (a * cos(f)),
                d.y * (a * cos(f)),
                a * sin(f)
            );
        }
        
        void main() {
          vLocalPos = position;
          vNormalUv = uv * 8.0;
          
          vec3 displacedPos = position;
          vec3 tangent = vec3(1.0, 0.0, 0.0);
          vec3 binormal = vec3(0.0, 1.0, 0.0);
          
          // Combine multiple Gerstner waves for realistic ocean spectrum shape
          // Speed values significantly reduced for a calmer, slower roll
          vec3 offset = vec3(0.0);
          offset += gerstnerWave(position.xy, vec2(1.0, 0.4), 0.15, 14.0, 0.25, uTime, tangent, binormal);
          offset += gerstnerWave(position.xy, vec2(0.7, -0.6), 0.18, 7.0, 0.35, uTime, tangent, binormal);
          offset += gerstnerWave(position.xy, vec2(-0.2, 0.8), 0.12, 3.5, 0.45, uTime, tangent, binormal);
          offset += gerstnerWave(position.xy, vec2(0.5, 0.2), 0.08, 1.5, 0.6, uTime, tangent, binormal);
          
          displacedPos += offset;
          vElev = offset.z;

          // Highly accurate analytical normals from the cross product of the surface derivatives
          vec3 approxNormal = normalize(cross(tangent, binormal));
          vNormal = normalMatrix * approxNormal;

          gl_Position = projectionMatrix * modelViewMatrix * vec4(displacedPos, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        precision highp float;
        varying vec3 vLocalPos;
        varying vec3 vNormal;
        varying vec2 vNormalUv;
        varying float vElev;

        uniform sampler2D uDataMap;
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
          
          // Dual-layer normal map sampling for a glassy, calm look
          // Scroll speed halved for slower, more majestic movement
          vec3 nrm1 = texture2D(uNormalMap, vNormalUv + vec2(uTime * 0.002, uTime * 0.004)).rgb * 2.0 - 1.0;
          vec3 nrm2 = texture2D(uNormalMap, vNormalUv * 1.5 - vec2(uTime * 0.003, uTime * 0.0015)).rgb * 2.0 - 1.0;
          vec3 combinedNrm = normalize(nrm1 + nrm2);
          
          // Blend with geometric normal
          vec3 finalNrm = normalize(vNormal + combinedNrm * vec3(0.15, 0.15, 1.0));

          // Directional shading (sun from above)
          vec3 sunDir = normalize(vec3(0.4, 1.0, 0.5));
          float diff = max(dot(finalNrm, sunDir), 0.15);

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

          // Restored standard specular highlight (less plasticky)
          vec3 viewDir = normalize(vec3(0.0, 0.0, 1.0));
          float specIntensity = pow(max(dot(reflect(-sunDir, finalNrm), viewDir), 0.0), 32.0);
          
          vec3 color = base * diff;
          color += vec3(1.0) * specIntensity * (0.15 + uSunHeight * 0.25);

          // Simulate depth of water color
          color = mix(color, uBaseColor * 0.4, 0.2);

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
      position={[WORLD.x1 / 2, 0.0, WORLD.z1 / 2]}
    >
      <primitive ref={matRef} object={material} attach="material" />
    </mesh>
  );
}
