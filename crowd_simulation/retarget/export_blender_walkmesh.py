"""Run inside Blender with the corrected campus open, passing -- path/to/mesh.npz."""

import sys
from pathlib import Path

import bpy
import numpy as np


def surface_arrays(scene):
    mesh_obj, = [o for o in scene.objects if o.type == "MESH" and o.name.startswith("WALKMESH |")]
    mesh = mesh_obj.data
    mesh.calc_loop_triangles()
    scale = scene.unit_settings.scale_length
    xyz = np.asarray([mesh_obj.matrix_world @ v.co for v in mesh.vertices], dtype=np.float32) * scale
    faces = np.asarray([t.vertices[:] for t in mesh.loop_triangles], dtype=np.int32)
    return xyz, faces


def main():
    output = Path(sys.argv[sys.argv.index("--") + 1])
    scene = bpy.context.scene
    xyz, faces = surface_arrays(scene)
    scale = scene.unit_settings.scale_length
    markers = sorted(bpy.data.collections["11_Destinations"].all_objects, key=lambda o: o.name)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output, xyz=xyz, faces=faces,
                        names=np.array([o.name for o in markers]),
                        anchors=np.array([o.matrix_world.translation[:] for o in markers]) * scale)
    print(f"Exported {len(xyz)} vertices, {len(faces)} triangles and {len(markers)} markers.")


if __name__ == "__main__":
    main()
