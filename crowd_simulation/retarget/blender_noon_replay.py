"""Blender background script: -- paired.json graph|flow new-replay.blend."""

import json
import math
import sys
from hashlib import sha256
from pathlib import Path

import bpy


def character(name, collection, mesh, material):
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.15
    collection.objects.link(root)

    def part(label, pos, scale, parent):
        obj = bpy.data.objects.new(f"{name} {label}", mesh)
        collection.objects.link(obj)
        obj.parent = parent
        obj.location, obj.scale = pos, scale
        obj.material_slots[0].link = "OBJECT"
        obj.material_slots[0].material = material
        return obj

    part("body", (0, 0, 1.07), (0.19, 0.27, 0.38), root)
    part("head", (0, 0, 1.61), (0.15, 0.15, 0.18), root)
    hips = []
    for side in (-1, 1):
        hip = bpy.data.objects.new(f"{name} hip {side}", None)
        collection.objects.link(hip)
        hip.parent = root
        hip.location = (0, side * 0.12, 0.8)
        hip.empty_display_size = 0.03
        part("leg", (0, 0, -0.37), (0.10, 0.10, 0.40), hip)
        hips.append(hip)
    return root, hips


def main():
    source, condition, target = sys.argv[sys.argv.index("--") + 1 :]
    target = Path(target).resolve()
    if target.exists() or target == Path(bpy.data.filepath).resolve():
        raise ValueError("Choose a new Blender output filename")
    data = json.loads(Path(source).read_text(encoding="utf8"))
    tracks = data["conditions"][condition]["tracks"]
    scene = bpy.context.scene
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from export_blender_walkmesh import surface_arrays

        xyz, faces = surface_arrays(scene)
    finally:
        sys.path.pop(0)
    if (
        scene.unit_settings.scale_length != 1
        or sha256(xyz.tobytes() + faces.tobytes()).hexdigest() != data["scene"]["sources"]["geometry"]
    ):
        raise ValueError("Replay requires the matching metre-scale corrected walkmesh")
    # The original scene remains loaded. A frame always represents 1/24 simulated second.
    scene.render.fps, scene.render.fps_base = 24, 1
    base = min(tr[0]["t_s"] for tr in tracks.values())

    def frame(t):
        return 1 + (t - base) * 24

    collection = bpy.data.collections.new("Noon release " + condition)
    scene.collection.children.link(collection)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8)
    prototype = bpy.context.object
    mesh = prototype.data
    materials = []
    for name, color in (("Group A", (0.86, 0.22, 0.06, 1)), ("Group B", (0.04, 0.42, 0.89, 1))):
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = color
        materials.append(mat)
    mesh.materials.append(materials[0])
    for p in data["schedules"]:
        name = p["agent"]
        root, hips = character(name, collection, mesh, materials[p["group"] % 2])
        root["group"] = p["group"]
        tr = list({row["t_s"]: row for row in tracks[name]}.values())
        for k, row in enumerate(tr):
            t = row["t_s"]
            root.location = row["xyz"]
            root.keyframe_insert(data_path="location", frame=frame(t))
            # A heading is constant along a straight segment. Reset it at the next vertex.
            root.rotation_euler[2] = row["heading_rad"]
            root.keyframe_insert(data_path="rotation_euler", frame=frame(t))
            end = tr[k + 1]["t_s"] if k + 1 < len(tr) else t
            moving = row["activity"] == "walking"
            times = [t]
            if moving:
                rate = row.get("speed_mps", p["speed_mps"]) / 1.45  # Strides per second.
                times.extend(
                    j / (4 * rate) for j in range(math.floor(t * 4 * rate) + 1, math.ceil(end * 4 * rate))
                )
            for key in times:
                angle = 0.42 * math.sin(2 * math.pi * rate * key) if moving else 0.0
                for hip, sign in zip(hips, (-1, 1)):
                    hip.rotation_euler[1] = sign * angle
                    hip.keyframe_insert(data_path="rotation_euler", frame=frame(key))
            if not moving and end > t:
                for hip in hips:
                    hip.keyframe_insert(data_path="rotation_euler", frame=frame(end) - 0.01)
        for obj in [root, *hips]:
            anim = obj.animation_data
            bag = anim.action.layers[0].strips[0].channelbag(anim.action_slot)
            for curve in bag.fcurves:
                interpolation = (
                    "CONSTANT" if obj == root and curve.data_path == "rotation_euler" else "LINEAR"
                )
                for key in curve.keyframe_points:
                    key.interpolation = interpolation
    bpy.data.objects.remove(prototype, do_unlink=True)
    scene.frame_start = 1
    scene.frame_end = math.ceil(frame(max(tr[-1]["t_s"] for tr in tracks.values())))
    for e in data["events"]:
        scene.timeline_markers.new(e["type"] + " " + e["region"], frame=round(frame(e["start_s"])))
        if e["type"] != "class_release":
            scene.timeline_markers.new(
                "Normal service " + e["region"], frame=round(frame(e["start_s"] + e["duration_s"]))
            )
    scene["noon_origin_s"] = base
    scene["schedule_sha256"] = data["schedule_sha256"]
    scene["trajectory_sha256"] = data["conditions"][condition]["trajectory_sha256"]
    scene.frame_set(max(1, min(scene.frame_end, round(frame(43260)))))
    target.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True)


if __name__ == "__main__":
    main()
