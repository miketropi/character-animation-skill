// Make a downloaded GLB usable in headless Blender: undo meshopt compression and quantization, then thin the mesh.
//
//   npm install --no-save @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer
//   node prepare_glb.mjs in.glb out.glb [triangles=60000]
//
// Skin weights, joints and UVs are kept. Generated characters often arrive with about a million triangles.
import { createRequire } from 'node:module';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

// Look for packages next to where the command is run, so the skill folder stays clean.
const need = createRequire(path.join(process.cwd(), 'package.json'));
const load = async (name) => {
  try {
    return await import(pathToFileURL(need.resolve(name)).href);
  } catch {
    console.error(`Missing package ${name}. Run:\n  npm install --no-save @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer`);
    process.exit(1);
  }
};
const pick = (m, k) => m[k] ?? m.default?.[k];

const [input, output, target = '60000'] = process.argv.slice(2);
if (!input || !output) {
  console.error('usage: node prepare_glb.mjs in.glb out.glb [triangles=60000]');
  process.exit(1);
}
const core = await load('@gltf-transform/core');
const ext = await load('@gltf-transform/extensions');
const fn = await load('@gltf-transform/functions');
const mo = await load('meshoptimizer');
const decoder = pick(mo, 'MeshoptDecoder');
const simplifier = pick(mo, 'MeshoptSimplifier');
await decoder.ready;
await simplifier.ready;

const io = new (pick(core, 'NodeIO'))()
  .registerExtensions(pick(ext, 'ALL_EXTENSIONS'))
  .registerDependencies({ 'meshopt.decoder': decoder });
const doc = await io.read(input);
const count = () => doc.getRoot().listMeshes().flatMap((m) => m.listPrimitives())
  .reduce((n, p) => n + (p.getIndices() ?? p.getAttribute('POSITION')).getCount() / 3, 0);

const before = count();
const steps = [pick(fn, 'dequantize')(), pick(fn, 'weld')()];
if (Number(target) < before) {
  steps.push(pick(fn, 'simplify')({ simplifier, ratio: Number(target) / before, error: 0.01 }));
}
await doc.transform(...steps);
for (const e of doc.getRoot().listExtensionsUsed()) {
  if (['EXT_meshopt_compression', 'KHR_mesh_quantization'].includes(e.extensionName)) e.dispose();
}
await io.write(output, doc);
console.log(`${input}: ${Math.round(before)} -> ${Math.round(count())} triangles, wrote ${output}`);
