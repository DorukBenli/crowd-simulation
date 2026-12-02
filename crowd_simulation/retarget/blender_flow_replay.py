"""Run inside the source Blender scene with -- replay.json destination.blend."""

import json
import math
import sys
from pathlib import Path

import bpy


def add_curve(collection, name, points, color, height, width):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = width
    curve.bevel_resolution = 2
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for p, (x, y, z) in zip(spline.points, points):
        p.co = (x, y, z + height, 1.)
    obj = bpy.data.objects.new(name, curve)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.)
    curve.materials.append(mat)
    obj.color = (*color, 1.)
    obj.show_in_front = True
    collection.objects.link(obj)


def main():
    source, target = map(Path, sys.argv[sys.argv.index("--") + 1:])
    if target.resolve() == Path(bpy.data.filepath).resolve() or target.exists():
        raise ValueError("Choose a new Blender output filename.")
    demo = json.loads(source.read_text(encoding="utf8"))
    collection = bpy.data.collections.new("15_Flow_Trajectories")
    bpy.context.scene.collection.children.link(collection)
    add_curve(collection, "Travelled from Main Gate", demo["travelled_xyz"], (.93, .85, .62), .55, .65)
    add_curve(collection, "Ordinary route to Engineering", demo["ordinary"]["trajectory_xyz"],
              (.02, .44, .95), .65, 1.1)
    add_curve(collection, "Replanned after congestion", demo["congested"]["trajectory_xyz"],
              (.92, .16, .03), 1., .6)
    event = demo["director_event"]
    x, y = event["center_xy"]
    z = demo["ordinary"]["trajectory_xyz"][0][2]
    ring = [(x + event["radius_m"]*math.cos(i*math.tau/96),
             y + event["radius_m"]*math.sin(i*math.tau/96), z) for i in range(97)]
    add_curve(collection, "Congestion zone", ring, (1., .65, .05), .55, .42)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.shading.color_type = "MATERIAL"
    bpy.ops.wm.save_as_mainfile(filepath=str(target.resolve()), copy=True)


if __name__ == "__main__":
    main()
