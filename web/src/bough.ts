import { BufferGeometry, Color, Float32BufferAttribute, Vector3 } from 'three';

export type Species = 'plane' | 'shrub' | 'blossom' | 'needle';

// Studio leaf and turned-tip swatches, in sRGB. Color converts them to linear light.
const greens = [0x557d47, 0x819c53, 0x416b4b, 0x688645, 0xc3ad37];
const tips = [0x688345, 0x92a55c, 0x537949, 0x80924a, 0xe2c94f];
const bark = new Color(0x655139), bud = new Color(0xd35b82), petal = new Color(0xffdce7);
const needle = new Color(0x406441), young = new Color(0x5c852f);
const front = new Vector3(0, 0, 1);
const turn = Math.PI * 2;

// Half outlines, petiole to apex: distance along the vein and distance across.
const palm = [[.09, .016], [.12, .24], [.31, .54], [.45, .35], [.73, .49], [.67, .21]];
const oval = [[.22, .24], [.52, .32], [.82, .21]];

/** One instanced spray, anchored at the original fork. +Y follows the leader. */
export function bough(species: Species, variant: number): BufferGeometry {
  const positions: number[] = [], colors: number[] = [], indices: number[] = [], blades: number[] = [];
  const green = new Color(greens[variant]), tip = new Color(tips[variant]);
  const shade = new Color(), point = new Vector3();
  // Local seed: generating another species or rebuilding a view never advances this one.
  let seed = 1947 + 137 * variant;
  function range(lo: number, hi: number) {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return lo + (hi - lo) * (seed / 4294967296);
  }

  function vertex(p: Vector3, color: Color, light: number, u = -1, v = 0) {
    positions.push(p.x, p.y, p.z);
    colors.push(color.r * light, color.g * light, color.b * light);
    blades.push(u, v);
    return positions.length / 3 - 1;
  }

  // Swept rings share vertices at bends. Lateral roots are buried in the parent.
  function stem(path: Vector3[], radius: number, rooted = false) {
    const tip = path.at(-1)!, count = path.length - 1;
    const axis = tip.clone().sub(path[count - 1]).normalize();
    const across = axis.clone().cross(front).normalize(), depth = axis.clone().cross(across);
    const first = positions.length / 3;
    for (let j = 0; j < count; j++) {
      const t = j / count, r = radius * (1 - .86 * t);
      const start = positions.length / 3;
      for (let i = 0; i < 4; i++) {
        const dir = i % 2 ? depth : across;
        point.copy(path[j]).addScaledVector(dir, i < 2 ? r : -r);
        if (rooted && !j) point.y = 0;
        const b = vertex(point, bark, .78 + .38 * t), c = start + (i + 1) % 4;
        if (j) indices.push(b - 4, c - 4, b, b, c - 4, c);
      }
    }
    // Each side has its own point normal; averaging around a sharp cone cancels it.
    const last = positions.length / 3 - 4;
    for (let i = 0; i < 4; i++) {
      indices.push(last + i, last + (i + 1) % 4, vertex(tip, bark, 1.16));
    }
    if (rooted) {
      const center = vertex(path[0], bark, .78);
      for (let i = 0; i < 4; i++) vertex(point.fromArray(positions, 3 * (first + i)), bark, .78);
      for (let i = 0; i < 4; i++) indices.push(center, center + 1 + (i + 1) % 4, center + 1 + i);
    }
  }

  function leaf(base: Vector3, along: Vector3, across: Vector3, length: number) {
    const plane = species === 'plane', outline = plane ? palm : oval;
    const normal = across.clone().cross(along);
    const light = (.6 + .77 * base.y) * range(.71, 1.31);
    if (species === 'blossom') shade.copy(young);
    else shade.copy(green).lerp(tip, range(0, .68));
    const maxLight = 1 / Math.max(shade.r, shade.g, shade.b);
    const fold = range(.13, .29), curl = range(.08, .22), skew = range(-.085, .085);
    function blade(u: number, v: number, gain: number) {
      // Raised midrib, folded margins, and a tip that rolls over the crease.
      point.copy(base).addScaledVector(along, u * length).addScaledVector(across, (v + skew * u * u) * length);
      point.addScaledVector(normal, (curl * u * (1 - u * 1.6) - fold * Math.abs(v)) * length);
      return vertex(point, shade, Math.min(gain * light, maxLight), u, v);
    }
    const hub = blade(.41, 0, 1.27), foot = blade(0, 0, .55), apex = blade(1, 0, 1.13);
    for (const sign of [-1, 1]) {
      const width = sign * range(.9, 1.1);
      let prev = foot;
      for (const [u, v] of outline) {
        const edge = blade(u, v * width, .78 + .25 * u + .07 * sign);
        if (sign > 0) indices.push(hub, prev, edge);
        else indices.push(hub, edge, prev);
        prev = edge;
      }
      if (sign > 0) indices.push(hub, prev, apex);
      else indices.push(hub, apex, prev);
    }
  }

  function flower(p: Vector3, along: Vector3, across: Vector3) {
    const normal = across.clone().cross(along);
    const radius = range(.047, .071), phase = range(0, turn);
    const heart = vertex(p, bud, .94);
    for (let i = 0; i < 5; i++) {
      const a = phase + i * turn / 5, cos = Math.cos(a), sin = Math.sin(a);
      const light = range(.73, 1), cup = range(.18, .42);
      const edge = (u: number, v: number) => {
        point.copy(p).addScaledVector(across, radius * (u * cos - v * sin))
          .addScaledVector(along, radius * (v * cos + u * sin))
          .addScaledVector(normal, radius * u * u * cup);
        return vertex(point, petal, light * u);
      };
      const a0 = edge(.64, -.41), a1 = edge(.97, -.26), a2 = edge(1, .24), a3 = edge(.64, .41);
      indices.push(heart, a0, a1, heart, a1, a2, heart, a2, a3);
    }
  }

  function shoot(from: Vector3, to: Vector3, inner = false) {
    const axis = to.clone().sub(from).normalize();
    const side = axis.clone().cross(front).normalize().applyAxisAngle(axis, range(-1.06, 1.06));
    const base = new Vector3(), along = new Vector3(), across = new Vector3();
    if (species === 'needle') {
      // Two feathered ranks curl towards the end of each twig.
      const count = inner ? 8 : 22;
      for (let i = 0; i < count; i++) {
        const t = i / count, sign = i % 2 ? -1 : 1;
        base.lerpVectors(from, to, t);
        across.copy(side).applyAxisAngle(axis, range(-.48, .48));
        along.copy(axis).multiplyScalar(range(.044, .078)).addScaledVector(across, sign * (.098 - .066 * t));
        const light = (.71 + .44 * base.y + .21 * t) * range(.72, 1.24);
        const a = vertex(base, needle, .62 * light);
        const b = vertex(point.copy(base).addScaledVector(axis, .017), needle, .81 * light);
        const c = vertex(point.copy(base).add(along), needle, light);
        const d = vertex(point.addScaledVector(axis, .006), needle, 1.15 * light);
        indices.push(a, b, c, c, b, d);
      }
      return;
    }
    const count = inner ? 1 : species === 'blossom' ? 2 : 4;
    const phase = range(-.53, .53);
    for (let i = 0; i < count; i++) {
      const last = i === count - 1 && !inner;
      base.lerpVectors(from, to, last ? 1 : (i + range(.24, .68)) / count);
      const angle = last ? range(-.41, .41) : (i % 2 ? -1 : 1) * range(.79, 1.53);
      across.copy(side).applyAxisAngle(axis, phase + range(-.61, .61));
      const cos = Math.cos(angle), sin = Math.sin(angle);
      along.copy(axis).multiplyScalar(cos).addScaledVector(across, sin);
      across.multiplyScalar(cos).addScaledVector(axis, -sin).applyAxisAngle(along, range(-.9, .9));
      const length = species === 'plane' ? range(.098, .142) : range(.108, .154);
      leaf(base, along, across, Math.min(length, base.y * .96));
      if (species === 'blossom') flower(base, along, across);
    }
  }

  const leader = [new Vector3()];
  const phase = range(0, turn);
  for (let i = 1; i <= 5; i++) {
    leader.push(new Vector3(.04 * Math.sin(phase + i), .166 * i, .024 * Math.cos(phase + i)));
  }
  stem(leader, .008, true);
  for (let i = 0; i < 10; i++) {
    const t = .63 + i * .403 + range(-.055, .055), j = Math.floor(t);
    const root = leader[j].clone().lerp(leader[j + 1], t - j);
    const side = i % 2 ? -1 : 1, depth = (i + variant) % 4 < 2 ? 1 : -1;
    const reach = side * (.33 + .044 * Math.sin(5 * root.y) - .42 * root.y ** 3);
    const fork = root.clone().add(new Vector3(reach * range(.32, .5), range(.015, .085), depth * range(.015, .059)));
    const end = root.clone().add(new Vector3(reach, range(.07, .17), depth * range(.071, .153)));
    const spur = fork.clone().add(new Vector3(reach * range(.1, .37), range(-.034, .139), -depth * range(.119, .211)));
    stem([root, fork, end], .0046);
    stem([fork, spur], .003);
    if (species !== 'blossom' || i % 2) shoot(root, fork, true);
    shoot(fork, end);
    shoot(fork, spur);
  }
  shoot(leader[4], leader[5]);

  // Preserve the fork while fitting the silhouette, never clip individual tips.
  let x = 0, y = 0, z = 0;
  for (let i = 0; i < positions.length; i += 3) {
    x = Math.max(x, Math.abs(positions[i]));
    y = Math.max(y, positions[i + 1]);
    z = Math.max(z, Math.abs(positions[i + 2]));
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3));
  geometry.setAttribute('color', new Float32BufferAttribute(colors, 3));
  geometry.setAttribute('blade', new Float32BufferAttribute(blades, 2));
  geometry.setIndex(indices);
  geometry.scale(.49 / x, 1 / y, .28 / z);
  geometry.computeVertexNormals();
  return geometry;
}
