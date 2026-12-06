import * as T from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
export function preview(host) {
  const renderer = new T.WebGLRenderer({ antialias: true, stencil: true });
  renderer.localClippingEnabled = true;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setClearColor(0xe3ebe1);
  host.append(renderer.domElement);
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(35, 1, 0.05, 3000);
  camera.up.set(0, 0, 1);
  const orbit = new OrbitControls(camera, renderer.domElement);
  const draw = () => renderer.render(scene, camera);
  orbit.addEventListener("change", draw);
  scene.add(new T.HemisphereLight(0xfff8e4, 0x748c80, 2.1));
  const light = new T.DirectionalLight(0xffffff, 2.3);
  light.position.set(-30, -45, 70);
  scene.add(light);
  const clip = new T.Plane(new T.Vector3(0, 0, -1), 0);
  let group, cap;
  const dispose = () => {
    if (group) {
      scene.remove(group);
      group.traverse((o) => {
        o.geometry?.dispose();
        o.material?.dispose();
        o.dispose?.();
      });
    }
  };
  new ResizeObserver(() => {
    camera.aspect = host.clientWidth / host.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(host.clientWidth, host.clientHeight);
    draw();
  }).observe(host);
  return {
    layer(z) {
      clip.constant = z;
      if (cap) cap.position.z = z;
      draw();
    },
    exact(c, mesh) {
      dispose();
      group = new T.Group();
      scene.add(group);
      renderer.clippingPlanes = [];
      const geo = new T.BufferGeometry();
      geo.setAttribute(
        "position",
        new T.BufferAttribute(mesh.vertProperties, 3),
      );
      geo.setIndex(new T.BufferAttribute(mesh.triVerts, 1));
      geo.computeVertexNormals();
      for (const [side, op] of [
        [T.BackSide, T.IncrementWrapStencilOp],
        [T.FrontSide, T.DecrementWrapStencilOp],
      ]) {
        const material = new T.MeshBasicMaterial({
          side,
          depthWrite: false,
          depthTest: false,
          colorWrite: false,
          clippingPlanes: [clip],
          stencilWrite: true,
          stencilFunc: T.AlwaysStencilFunc,
          stencilZPass: op,
          stencilZFail: op,
          stencilFail: op,
        });
        const surface = new T.Mesh(geo, material);
        surface.renderOrder = 1;
        group.add(surface);
      }
      cap = new T.Mesh(
        new T.PlaneGeometry(c.box_x, c.box_y),
        new T.MeshStandardMaterial({
          color: 0xe6b08b,
          side: T.DoubleSide,
          stencilWrite: true,
          stencilRef: 0,
          stencilFunc: T.NotEqualStencilFunc,
        }),
      );
      cap.position.set(c.box_x / 2, c.box_y / 2, clip.constant);
      cap.renderOrder = 2;
      cap.onAfterRender = () => renderer.clearStencil();
      group.add(cap);
      const surface = new T.Mesh(
        geo,
        new T.MeshStandardMaterial({ color: 0xd38e64, clippingPlanes: [clip] }),
      );
      surface.renderOrder = 3;
      group.add(surface);
      draw();
    },
    show(c, s) {
      cap = null;
      dispose();
      group = new T.Group();
      scene.add(group);
      const x = c.box_x,
        y = c.box_y,
        z = c.box_z;
      renderer.clippingPlanes = [
        clip,
        new T.Plane(new T.Vector3(1, 0, 0), 0),
        new T.Plane(new T.Vector3(-1, 0, 0), x),
        new T.Plane(new T.Vector3(0, 1, 0), 0),
        new T.Plane(new T.Vector3(0, -1, 0), y),
        new T.Plane(new T.Vector3(0, 0, 1), 0),
      ];
      const stones = new T.InstancedMesh(
        new T.IcosahedronGeometry(1, 1),
        new T.MeshStandardMaterial({
          color: 0xd38e64,
          roughness: 0.89,
          side: T.DoubleSide,
        }),
        s.r.length,
      );
      const temp = new T.Object3D();
      for (let i = 0; i < s.r.length; i++) {
        temp.position.set(s.x[i], s.y[i], s.z[i]);
        temp.scale.setScalar(s.r[i]);
        temp.updateMatrix();
        stones.setMatrixAt(i, temp.matrix);
      }
      group.add(stones);
      const floor = new T.Mesh(
        new T.BoxGeometry(x, y, c.wall_floor_mm),
        new T.MeshStandardMaterial({ color: 0x587c68 }),
      );
      floor.position.set(x / 2, y / 2, c.wall_floor_mm / 2);
      group.add(floor);
      function frame(w, d, bottom) {
        const box = new T.BoxGeometry(w, d, z - bottom),
          edges = new T.EdgesGeometry(box);
        box.dispose();
        const lines = new T.LineSegments(
          edges,
          new T.LineBasicMaterial({ color: 0x426456 }),
        );
        lines.position.set(x / 2, y / 2, (z + bottom) / 2);
        group.add(lines);
      }
      frame(x, y, 0);
      frame(x - 2 * c.wall_side_mm, y - 2 * c.wall_side_mm, c.wall_floor_mm);
      orbit.target.set(x / 2, y / 2, z / 2);
      const size = Math.max(x, y, z);
      camera.position
        .copy(orbit.target)
        .add(new T.Vector3(1.45, -1.85, 1.3).multiplyScalar(size));
      orbit.update();
      draw();
    },
  };
}
