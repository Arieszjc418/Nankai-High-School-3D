import {
  Color, CubeCamera, DoubleSide, HemisphereLight, LinearMipmapLinearFilter, MeshDepthMaterial, MeshStandardMaterial, ShaderChunk,
  OrthographicCamera, RedFormat, Vector3, Vector4, WebGLCubeRenderTarget, WebGLRenderTarget,
} from 'three';
import type { Box3, Mesh, MeshLambertMaterial, Scene, WebGLRenderer } from 'three';

// Reserved layers are only seen by the bake cameras. No geometry is duplicated.
const contactLayer = 1;
const reflectionLayer = 2;
const mipmaps = { generateMipmaps: true, minFilter: LinearMipmapLinearFilter } as const;
const glazing = /-(?:glass|glazing|pane|fx-sky|fx-glint|xiangyu-fx-slate)$/;
// Feather the edge of the local sun tile rather than cutting off tree shadows.
const daylight = ShaderChunk.lights_fragment_begin.replace(
  'directionalLightShadow.shadowIntensity,',
  `directionalLightShadow.shadowIntensity * (exterior ?
    1.0 - smoothstep(0.38, 0.5, max(abs(vDirectionalShadowCoord[ i ].x - 0.5),
                                   abs(vDirectionalShadowCoord[ i ].y - 0.5))) : 1.0),`);

export class CourtyardLight {
  private readonly ground = new WebGLRenderTarget(1024, 2048, { ...mipmaps, format: RedFormat });
  private readonly plan = new Vector4();
  private readonly north = new WebGLCubeRenderTarget(192, mipmaps);
  private readonly south = new WebGLCubeRenderTarget(192, mipmaps);
  private readonly exterior = { value: false };
  private baked = false;

  includeSpray(mesh: Mesh) {
    // The depth override has no alpha texture; only capture sprays in reflections.
    mesh.layers.enable(reflectionLayer);
  }

  include(mesh: Mesh, box: Box3) {
    const { min, max } = box;
    if (max.y > .14 && min.y < 7) mesh.layers.enable(contactLayer);
    // The probes only need the major silhouettes, paved surfaces and tree sprays.
    // Exclude all probe users: reading from the active cube creates a feedback loop.
    if (!(mesh.material instanceof MeshStandardMaterial) || mesh.material.metalness > 0 || glazing.test(mesh.material.name)) return;
    const span = Math.max(max.x - min.x, max.z - min.z);
    if (span > 6 && (max.y < .25 || (min.y < 1 && max.y > 4))) mesh.layers.enable(reflectionLayer);
  }

  shade(material: MeshStandardMaterial | MeshLambertMaterial) {
    const glass = glazing.test(material.name);
    const probe = material.name.startsWith('south-') ? this.south : this.north;
    const metal = material instanceof MeshStandardMaterial && material.metalness > 0;
    material.customProgramCacheKey = () => glass ? 'campus-glass' : metal ? 'campus-metal' : 'campus-ground';
    material.onBeforeCompile = shader => {
      shader.uniforms.exterior = this.exterior;
      shader.uniforms.campusPlan = { value: this.plan };
      shader.uniforms.contact = { value: this.ground.texture };
      shader.fragmentShader = `
        uniform bool exterior;
        uniform vec4 campusPlan;
        uniform sampler2D contact;
      ` + shader.fragmentShader.replace('#include <lights_fragment_begin>', daylight).replace('#include <aomap_fragment>', `
        #include <aomap_fragment>
        vec3 campusPosition = cameraPosition - vViewPosition * mat3(viewMatrix);
        if (exterior && campusPosition.y < 18.0) {
          vec2 uvPlan = (campusPosition.xz - campusPlan.xy) * campusPlan.zw;
          // Lower storeys see less open sky in a narrow court. Sample on the
          // outward side of the wall, rather than counting its own footprint.
          vec2 outward = (normal * mat3(viewMatrix)).xz;
          float shelter = textureLod(contact, uvPlan + outward * 2.5 * campusPlan.zw, 5.0).r;
          reflectedLight.indirectDiffuse *= 1.0 - 0.44 * shelter * (1.0 - smoothstep(0.0, 18.0, campusPosition.y));
          if (campusPosition.y < 2.0) {
            // Step off the receiver itself: a vertical stone face under a tree
            // still sees diffuse light from the pavement in front of it.
            vec2 outside = uvPlan + outward * campusPlan.zw;
            float nearby = textureLod(contact, outside, 1.25).r;
            float base = textureLod(contact, outside, 3.5).r;
            float occlusion = nearby * 0.35 + base * 0.25;
            reflectedLight.indirectDiffuse *= 1.0 - occlusion * (1.0 - smoothstep(0.0, 2.0, campusPosition.y));
          }
        }
      `);
      if (!glass && !metal) return;
      // The hemisphere only fills diffuse light. Restore grazing reflections on
      // oxidised bronze and steel without adding another diffuse term.
      shader.uniforms.courtyard = { value: probe.texture };
      shader.fragmentShader = 'uniform samplerCube courtyard;\n' + shader.fragmentShader.replace(
        '#include <opaque_fragment>', `
          if (exterior) {
            vec3 ray = reflect(-geometryViewDir, normal) * mat3(viewMatrix);
            // Vertical parallax to the courtyard skyline, roughly 38 m away.
            ray.y += (campusPosition.y - 7.0) / 38.0;
            float angle = 1.0 - saturate(dot(normal, geometryViewDir));
            float grazing = pow4(angle) * angle;
            ${glass ? `
              vec3 reflected = textureLod(courtyard, ray, 3.0 * roughnessFactor).rgb;
              outgoingLight = mix(outgoingLight, reflected, 0.17 + 0.83 * grazing);
            ` : `
              vec3 reflected = textureLod(courtyard, ray, 6.5 * roughnessFactor).rgb;
              vec3 specular = mix(material.specularColor, vec3(1.0), grazing);
              outgoingLight += reflected * specular * (1.0 - 0.55 * roughnessFactor);
            `}
          }
          #include <opaque_fragment>
        `);
    };
  }

  setExterior(outdoor: boolean, renderer: WebGLRenderer, scene: Scene, bounds: Box3) {
    this.exterior.value = outdoor;
    if (!outdoor || this.baked) return;
    const { min, max } = bounds;
    const w = max.x - min.x + 8, h = max.z - min.z + 8;
    this.plan.set(min.x - 4, min.z - 4, 1 / w, 1 / h);
    // Look upward from just above the paving: the first occluder is strongest
    // at a footing, weaker under a bench or tree. Mips integrate support radii.
    const under = new OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, .14, 7);
    under.position.set((min.x + max.x) / 2, 0, (min.z + max.z) / 2);
    under.rotation.x = Math.PI / 2;
    under.layers.set(contactLayer);
    const depth = new MeshDepthMaterial({ side: DoubleSide });
    const background = scene.background;
    const update = renderer.shadowMap.needsUpdate;
    renderer.shadowMap.needsUpdate = false;
    scene.background = new Color(0);
    scene.overrideMaterial = depth;
    renderer.setRenderTarget(this.ground);
    renderer.render(scene, under);
    renderer.setRenderTarget(null);
    scene.overrideMaterial = null;
    scene.background = background;
    depth.dispose();
    // Fixed points in the open forecourts, independent of all survey/view cameras.
    const sky = new HemisphereLight(0xe4f1ff, 0xe1dace, 2.85);
    sky.layers.set(reflectionLayer);
    scene.add(sky);
    for (const [target, position] of [[this.north, new Vector3(-112, 7, -16)],
      [this.south, new Vector3(-61, 7, 221)]] as const) {
      const cube = new CubeCamera(1, 105, target);
      cube.layers.set(reflectionLayer);
      cube.position.copy(position);
      cube.update(renderer, scene);
    }
    scene.remove(sky);
    renderer.shadowMap.needsUpdate = update;
    this.baked = true;
  }

  dispose() {
    this.ground.dispose();
    this.north.dispose();
    this.south.dispose();
  }
}
