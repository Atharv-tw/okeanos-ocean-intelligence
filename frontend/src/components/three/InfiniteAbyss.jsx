import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { effectiveSunHeight } from "@/lib/timeOfDay";

/**
 * Infinite abyss: a giant inverted cylinder that surrounds the scene with a
 * vertical gradient (surface blue at top, near-black at bottom) so that no
 * matter which direction the user rotates, they never see the "edge" of the
 * ocean. Fully covers the horizon underwater.
 */
export default function InfiniteAbyss({ day, timeMode }) {
  const sun = effectiveSunHeight(day, timeMode);

  const mat = useMemo(() => {
    return new THREE.ShaderMaterial({
      uniforms: {
        uSun: { value: sun },
      },
      side: THREE.BackSide,
      depthWrite: false,
      transparent: true,
      vertexShader: /* glsl */ `
        varying vec3 vWorld;
        void main() {
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorld = wp.xyz;
          gl_Position = projectionMatrix * viewMatrix * wp;
        }
      `,
      fragmentShader: /* glsl */ `
        varying vec3 vWorld;
        uniform float uSun;

        void main() {
          float y = vWorld.y;
          float t = clamp((4.0 - y) / 84.0, 0.0, 1.0);
          vec3 daySurface = vec3(0.11, 0.36, 0.55);
          vec3 nightSurface = vec3(0.01, 0.03, 0.09);
          vec3 surfaceCol = mix(nightSurface, daySurface, smoothstep(0.15, 0.7, uSun));
          vec3 abyss = vec3(0.003, 0.008, 0.022);
          vec3 col = mix(surfaceCol, abyss, pow(t, 1.4));
          // Radial alpha: FULLY transparent close to the domain (science must
          // shine through), gradually opaque only far away to hide the horizon
          // "edge" of the science volume.
          float ring = length(vec2(vWorld.x - 30.0, vWorld.z + 12.0));
          float alpha = smoothstep(70.0, 240.0, ring);
          gl_FragColor = vec4(col, alpha * 0.85);
        }
      `,
    });
  }, [sun]);

  useFrame(() => {
    mat.uniforms.uSun.value = sun;
  });

  return (
    <mesh position={[30, -40, -12]} renderOrder={-100}>
      <cylinderGeometry args={[260, 260, 200, 32, 1, true]} />
      <primitive object={mat} attach="material" />
    </mesh>
  );
}
