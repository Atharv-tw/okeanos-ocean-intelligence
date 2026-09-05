import { useMemo } from "react";
import * as THREE from "three";
import { sunHeight, sunPosition } from "@conflict/lib/timeOfDay";

/**
 * A giant sphere painted with a gradient sky that shifts from noon-blue → dusk-orange
 * → midnight-navy as the timeline plays. Drives ambient tone for the whole scene.
 */
export default function SkyDome({ day }) {
  const h = sunHeight(day);
  const [sx, sy, sz] = sunPosition(day, 1); // normalised for shader

  const material = useMemo(() => {
    const uniforms = {
      uSunDir: { value: new THREE.Vector3(sx, sy, sz).normalize() },
      uSunHeight: { value: h },
    };
    return new THREE.ShaderMaterial({
      uniforms,
      side: THREE.BackSide,
      depthWrite: false,
      vertexShader: /* glsl */ `
        varying vec3 vDir;
        void main() {
          vDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: /* glsl */ `
        varying vec3 vDir;
        uniform vec3 uSunDir;
        uniform float uSunHeight;

        vec3 mix3(vec3 a, vec3 b, float t) { return mix(a, b, clamp(t, 0.0, 1.0)); }

        void main() {
          float y = clamp(vDir.y, -1.0, 1.0);
          // Day palette
          vec3 dayZenith  = vec3(0.29, 0.61, 0.94);   // sky blue
          vec3 dayHorizon = vec3(0.78, 0.88, 0.98);   // pale haze
          // Night palette
          vec3 nightZenith  = vec3(0.005, 0.02, 0.06); // near black-navy
          vec3 nightHorizon = vec3(0.02, 0.06, 0.12);
          // Dusk / dawn tint (blend in around sunHeight 0.15..0.55)
          vec3 duskZenith  = vec3(0.20, 0.10, 0.35);
          vec3 duskHorizon = vec3(0.98, 0.42, 0.20);

          float dayW  = smoothstep(0.35, 0.75, uSunHeight);
          float duskW = smoothstep(0.05, 0.35, uSunHeight) * (1.0 - dayW);
          float nightW = 1.0 - dayW - duskW;

          float t = pow(1.0 - max(y, 0.0), 3.0);
          vec3 dayCol   = mix(dayZenith, dayHorizon, t);
          vec3 nightCol = mix(nightZenith, nightHorizon, t);
          vec3 duskCol  = mix(duskZenith, duskHorizon, t);

          vec3 sky = dayCol * dayW + duskCol * duskW + nightCol * nightW;

          // Sun disk + halo
          float sunDot = dot(normalize(vDir), uSunDir);
          float sunDisc = smoothstep(0.9995, 0.9998, sunDot);
          float sunHalo = pow(max(sunDot, 0.0), 90.0) * (0.4 + 0.6 * dayW);
          vec3 sunColor = mix(vec3(1.0, 0.55, 0.25), vec3(1.0, 0.98, 0.92), dayW);
          sky += sunDisc * sunColor * 2.0 + sunHalo * sunColor * 0.6;

          // Moon (opposite direction) at night
          float moonDot = dot(normalize(vDir), -uSunDir);
          float moon = smoothstep(0.9994, 0.9998, moonDot) * (1.0 - dayW);
          sky += moon * vec3(0.85, 0.92, 1.0) * 1.5;

          gl_FragColor = vec4(sky, 1.0);
        }
      `,
    });
  }, [sx, sy, sz, h]);

  return (
    <mesh material={material}>
      <sphereGeometry args={[220, 32, 24]} />
    </mesh>
  );
}
