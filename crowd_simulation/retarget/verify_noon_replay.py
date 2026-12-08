"""In Blender: -- paired.json graph|flow preview.png. Verify saved animation and render one frame."""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def main():
    source, condition, preview = sys.argv[sys.argv.index("--") + 1 :]
    run = json.loads(Path(source).read_text(encoding="utf8"))
    scene = bpy.context.scene
    data = run["conditions"][condition]
    if (
        data["trajectory_sha256"] != scene["trajectory_sha256"]
        or run["schedule_sha256"] != scene["schedule_sha256"]
    ):
        raise ValueError("Replay and simulation hashes differ")
    max_error = 0.0
    for agent, track in data["tracks"].items():
        root = bpy.data.objects[agent]
        anim = root.animation_data
        bag = anim.action.layers[0].strips[0].channelbag(anim.action_slot)
        curves = sorted((f for f in bag.fcurves if f.data_path == "location"), key=lambda f: f.array_index)
        if len(curves) != 3:
            raise ValueError("Missing animated XYZ channels")
        for a, b in zip(track, track[1:]):
            t = (a["t_s"] + b["t_s"]) / 2
            frame = 1 + (t - scene["noon_origin_s"]) * 24
            measured = Vector([f.evaluate(frame) for f in curves])
            expected = (Vector(a["xyz"]) + Vector(b["xyz"])) / 2
            max_error = max(max_error, (measured - expected).length)
    if max_error > 0.015:
        raise ValueError(f"Replay position differs by {max_error:.4f} m")
    first_track = data["tracks"][run["schedules"][0]["agent"]]
    walking = [r for r in first_track if r["activity"] == "walking"]
    row = (
        next((r for r in walking if r["t_s"] > walking[0]["t_s"] + 35), walking[0])
        if walking
        else first_track[0]
    )
    frame = 1 + (row["t_s"] - scene["noon_origin_s"]) * 24
    scene.frame_set(math.floor(frame), subframe=frame % 1)
    focus = Vector(row["xyz"])
    camera = bpy.data.cameras.new("Replay inspection")
    eye = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(eye)
    eye.location = focus + Vector((4, -6, 4))
    eye.rotation_euler = (focus + Vector((0, 0, 0.85)) - eye.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = eye
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 640, 360, 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(Path(preview).resolve())
    bpy.ops.render.render(write_still=True)
    print(json.dumps(dict(condition=condition, agents=len(data["tracks"]), max_midpoint_error_m=max_error)))


if __name__ == "__main__":
    main()
