import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { WORLD } from "@/components/three/OceanScene";

/**
 * Underwater caustics ΓÇö animated Worley-style light shafts + ripples applied
 * as an additive plane. Placed just below the surface, fading toward deeper
 * layers so diving feels physically real.
 */
export default function Caustics({ state }) {
  const matRef = useRef();
  const meshRef = useRef();
  const dataW = WORLD.x1 - WORLD.x0;
  const dataH = Math.abs(WORLD.z1 - WORLD.z0);
  const width = dataW * 5;
  const height = dataH * 5;

  const mat = useMemo(() => {
    return new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      uniforms: {
        uTime: { value: 0 },
        uIntensity: { value: 0.8 },
      },
      vertexShader: /* glsl */ `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        varying vec2 vUv;
        uniform float uTime;
        uniform float uIntensity;

        vec2 hash(vec2 p) {
          p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
          return -1.0 + 2.0 * fract(sin(p) * 43758.5453123);
        }
        // Worley-ish caustic function
        float caustic(vec2 uv, float t) {
          vec2 p = uv * 8.0;
          p += vec2(t * 0.15, t * 0.12);
          float d = 1.0;
          for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
              vec2 g = vec2(float(i), float(j));
              vec2 o = hash(floor(p) + g) * 0.5 + 0.5;
              o = 0.5 + 0.5 * sin(t * 0.6 + 6.2831 * o);
              vec2 r = g + o - fract(p);
              d = min(d, dot(r, r));
            }
          }
          return 1.0 - smoothstep(0.0, 0.4, d);
        }

        void main() {
          float c1 = caustic(vUv, uTime);
          float c2 = caustic(vUv * 1.3 + vec2(0.4), uTime * 1.2 + 2.0);
          float c = pow(max(c1, c2) * 0.9 + min(c1, c2) * 0.2, 1.3);
          vec3 col = mix(vec3(0.35, 0.75, 0.95), vec3(1.0, 1.0, 0.98), c * 0.8);
          gl_FragColor = vec4(col, c * uIntensity);
        }
      `,
    });
  }, []);

  useFrame(({ clock }) => {
    if (matRef.current) matRef.current.uniforms.uTime.value = clock.elapsedTime;
    if (meshRef.current) {
      const d = state.depthSmooth ?? state.depth;
      // caustics fade with depth (strongest near surface, none past 150m)
      const intensity = Math.max(0, 1.0 - d / 150) * 0.85;
      matRef.current.uniforms.uIntensity.value = intensity;
      // ride just below the current view depth
      meshRef.current.position.y = -(d) * (state.verticalExaggeration / 1000) * 8 - 0.4;
      meshRef.current.visible = intensity > 0.02;
    }
  });

  return (
    <mesh
      ref={meshRef}
      position={[WORLD.x1 / 2, -0.4, WORLD.z1 / 2]}
      rotation={[-Math.PI / 2, 0, 0]}
      renderOrder={2}
    >
      <planeGeometry args={[width, height, 1, 1]} />
      <primitive ref={matRef} object={mat} attach="material" />
    </mesh>
  );
}
