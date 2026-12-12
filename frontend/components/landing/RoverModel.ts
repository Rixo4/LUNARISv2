import * as THREE from "three";

export interface RoverRig {
  group: THREE.Group;
  /** Pure time-driven update (scrub-safe). `edgeFade` in [0, 1] fades wireframe edges in on event switch. */
  update: (t: number, camera: THREE.PerspectiveCamera, edgeFade: number) => void;
  dispose: () => void;
}

/**
 * Procedural 6-wheel rocker-bogie rover for the Scene 6-7 callout card.
 * Dark faces (#05070b) with near-white EdgesGeometry (#D6D6D6) and red LED (#D8382A).
 * Built from <= 20 primitives, no textures, no shadows.
 */
export function createRoverRig(): RoverRig {
  const group = new THREE.Group();
  const geometries: THREE.BufferGeometry[] = [];
  const materials: THREE.Material[] = [];

  const trackGeo = <T extends THREE.BufferGeometry>(g: T): T => {
    geometries.push(g);
    return g;
  };
  const trackMat = <T extends THREE.Material>(m: T): T => {
    materials.push(m);
    return m;
  };

  const bodyMat = trackMat(
    new THREE.MeshBasicMaterial({
      color: 0x05070b,
      polygonOffset: true,
      polygonOffsetFactor: 1,
      polygonOffsetUnits: 1,
    })
  );
  const edgeMat = trackMat(
    new THREE.LineBasicMaterial({
      color: 0xd6d6d6,
      transparent: true,
      opacity: 0.92,
    })
  );
  const ledMat = trackMat(
    new THREE.MeshBasicMaterial({
      color: 0xd8382a,
      transparent: true,
      opacity: 1,
    })
  );

  const addPart = (
    parent: THREE.Object3D,
    geo: THREE.BufferGeometry,
    pos: [number, number, number],
    rot: [number, number, number] = [0, 0, 0],
    edgeAngle = 18
  ) => {
    trackGeo(geo);
    const mesh = new THREE.Mesh(geo, bodyMat);
    mesh.position.set(pos[0], pos[1], pos[2]);
    mesh.rotation.set(rot[0], rot[1], rot[2]);
    const edges = new THREE.LineSegments(trackGeo(new THREE.EdgesGeometry(geo, edgeAngle)), edgeMat);
    mesh.add(edges);
    parent.add(mesh);
    return mesh;
  };

  const rover = new THREE.Group();
  group.add(rover);

  // Chassis body box
  addPart(rover, new THREE.BoxGeometry(1.06, 0.26, 0.68), [0, 0.18, 0]);

  // Slightly tilted solar deck on top of chassis
  addPart(rover, new THREE.BoxGeometry(1.16, 0.035, 0.78), [-0.04, 0.35, 0], [0, 0, 0.1]);

  // 6 cylinder wheels (3 per side) + radial spoke edge line so spin is clearly readable
  const wheels: THREE.Object3D[] = [];
  const wheelX = [-0.52, 0.0, 0.52];
  const wheelZ = [-0.46, 0.46];
  const wheelGeo = trackGeo(new THREE.CylinderGeometry(0.155, 0.155, 0.13, 14));
  const wheelEdgeGeo = trackGeo(new THREE.EdgesGeometry(wheelGeo, 15));
  const spokeGeo = trackGeo(
    new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-0.14, 0.068, 0),
      new THREE.Vector3(0.14, 0.068, 0),
      new THREE.Vector3(0, 0.068, -0.14),
      new THREE.Vector3(0, 0.068, 0.14),
      new THREE.Vector3(-0.14, -0.068, 0),
      new THREE.Vector3(0.14, -0.068, 0),
    ])
  );

  for (const x of wheelX) {
    for (const z of wheelZ) {
      const hub = new THREE.Group();
      hub.position.set(x, -0.1, z);
      const wheelMesh = new THREE.Mesh(wheelGeo, bodyMat);
      wheelMesh.rotation.x = Math.PI / 2;
      wheelMesh.add(new THREE.LineSegments(wheelEdgeGeo, edgeMat));
      wheelMesh.add(new THREE.LineSegments(spokeGeo, edgeMat));
      hub.add(wheelMesh);
      rover.add(hub);
      wheels.push(hub);
    }
  }

  // 4 thin rocker-bogie suspension links (2 per side)
  for (const side of [-1, 1]) {
    const z = side * 0.39;
    // Front rocker arm (front wheel to mid chassis pivot)
    addPart(rover, new THREE.BoxGeometry(0.62, 0.032, 0.032), [0.26, 0.05, z], [0, 0, -0.34]);
    // Rear bogie arm (rear wheel to mid wheel)
    addPart(rover, new THREE.BoxGeometry(0.6, 0.032, 0.032), [-0.26, -0.02, z], [0, 0, 0.24]);
  }

  // Mast + panning camera head + tiny red beacon LED on top
  addPart(rover, new THREE.BoxGeometry(0.055, 0.42, 0.055), [0.34, 0.56, 0.14]);
  const mastHead = new THREE.Group();
  mastHead.position.set(0.34, 0.79, 0.14);
  rover.add(mastHead);

  addPart(mastHead, new THREE.BoxGeometry(0.15, 0.11, 0.24), [0, 0, 0]);
  // Twin camera lenses on front (+X)
  addPart(mastHead, new THREE.CylinderGeometry(0.026, 0.026, 0.04, 10), [0.085, 0, -0.05], [0, 0, Math.PI / 2]);
  addPart(mastHead, new THREE.CylinderGeometry(0.026, 0.026, 0.04, 10), [0.085, 0, 0.05], [0, 0, Math.PI / 2]);

  const ledMesh = new THREE.Mesh(trackGeo(new THREE.SphereGeometry(0.032, 10, 10)), ledMat);
  ledMesh.position.set(0, 0.085, 0);
  mastHead.add(ledMesh);

  // Faint circular scrolling ground grid under the rover, fading smoothly at the edge
  const groundMat = trackMat(
    new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: {
        uScroll: { value: 0 },
        uOpacity: { value: 1 },
      },
      vertexShader: `
        varying vec2 vLocal;
        void main() {
          vLocal = position.xy;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform float uScroll;
        uniform float uOpacity;
        varying vec2 vLocal;
        void main() {
          float r = length(vLocal);
          float radialFade = 1.0 - smoothstep(0.65, 1.65, r);
          if (radialFade <= 0.001) discard;
          vec2 g = vec2(vLocal.x + uScroll, vLocal.y) * 3.2;
          vec2 cell = abs(fract(g - 0.5) - 0.5) / fwidth(g);
          float line = 1.0 - min(min(cell.x, cell.y), 1.0);
          float alpha = line * radialFade * 0.24 * uOpacity;
          gl_FragColor = vec4(0.84, 0.84, 0.84, alpha);
        }
      `,
    })
  );
  const groundMesh = new THREE.Mesh(trackGeo(new THREE.PlaneGeometry(3.4, 3.4)), groundMat);
  groundMesh.rotation.x = -Math.PI / 2;
  groundMesh.position.y = -0.258;
  group.add(groundMesh);

  const update = (t: number, camera: THREE.PerspectiveCamera, edgeFade: number) => {
    const fade = Math.max(0, Math.min(1, edgeFade));
    edgeMat.opacity = 0.92 * fade;
    groundMat.uniforms.uOpacity.value = fade;

    // Camera slowly orbits the rover: 1 full turn per ~14s at ~20 deg elevation
    const orbitAngle = (t / 14) * Math.PI * 2 + 0.55;
    const elev = (20 * Math.PI) / 180;
    const dist = 2.65;
    camera.position.set(
      Math.cos(orbitAngle) * Math.cos(elev) * dist,
      Math.sin(elev) * dist + 0.16,
      Math.sin(orbitAngle) * Math.cos(elev) * dist
    );
    camera.lookAt(0.05, 0.18, 0);

    // Wheels spin forward (+X drive -> negative Z rotation), ground scrolls opposite
    const wheelAngle = -t * 1.45;
    for (let i = 0; i < wheels.length; i++) {
      wheels[i].rotation.z = wheelAngle;
    }
    groundMat.uniforms.uScroll.value = t * (0.155 * 1.45);

    // Mast head pans +/-40 degrees
    mastHead.rotation.y = Math.sin(t * 0.85) * ((40 * Math.PI) / 180);

    // Red LED pulses on a 2.4s cycle
    const pulse = 0.3 + 0.7 * (0.5 + 0.5 * Math.sin((t / 2.4) * Math.PI * 2));
    ledMat.opacity = pulse * fade;
  };

  const dispose = () => {
    geometries.forEach((g) => g.dispose());
    materials.forEach((m) => m.dispose());
  };

  return { group, update, dispose };
}
