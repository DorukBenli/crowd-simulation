"""Blender 5.0 background script. Pass -- <export.json> <new.blend>."""
import bpy, math, sys, json
from pathlib import Path
from mathutils import Vector

src,out=map(Path,sys.argv[sys.argv.index("--")+1:])
if out.exists() or out.resolve()==Path(bpy.data.filepath).resolve():
    raise FileExistsError("Use a new output path to preserve the base scene")
data=json.loads(src.read_text(encoding="utf-8"))
runs=data["runs"]
scene=bpy.context.scene
for c in bpy.data.collections:
    if c.name=="15_Flow_Trajectories":
        c.hide_viewport=c.hide_render=True
layer=bpy.data.collections.new("18  |  Behaviour transfer")
scene.collection.children.link(layer)
scene.render.fps=24
scene.frame_start=1
frames=36.
bounds=[]
def material(label,color):
    m=bpy.data.materials.new(label)
    m.diffuse_color=(*color,1.)
    m.use_nodes=True
    node=m.node_tree.nodes.get("Principled BSDF")
    node.inputs["Base Color"].default_value=m.diffuse_color
    node.inputs["Emission Color"].default_value=m.diffuse_color
    node.inputs["Emission Strength"].default_value=.8
    return m

def add(label,geo,mat):
    obj=bpy.data.objects.new(label,geo)
    layer.objects.link(obj)
    obj.show_in_front=True
    geo.materials.append(mat)
    obj.color=mat.diffuse_color
    return obj

def marker(label,mat,radius):
    import bmesh
    mesh=bpy.data.meshes.new(label)
    bm=bmesh.new()
    bmesh.ops.create_icosphere(bm,subdivisions=3,radius=radius)
    bm.to_mesh(mesh)
    bm.free()
    return add(label,mesh,mat)

def line(label,trace,mat,width,height):
    geo=bpy.data.curves.new(label,"CURVE")
    geo.dimensions="3D"
    geo.bevel_depth=width
    geo.bevel_resolution=3
    spline=geo.splines.new("POLY")
    spline.points.add(len(trace)-1)
    for p,(_,x,y,z) in zip(spline.points,trace):
        p.co=(x,y,z+height,1.)
    return add(label,geo,mat)

duration=0.
for j,(key,label,color) in enumerate([("A","Before",(.01,.38,.91)),("A edited","Edited",(1.,.25,.035))]):
    row=runs[key]
    if not row["feasible"]: raise ValueError(row["reason"])
    mat=material(label,color)
    trace=row["trace"]
    duration=max(duration,row["task"]["budget"])
    name=label+"  |  "+row["label"]
    line("Route  |  "+name,trace,mat,1.35-.6*j,.65+.24*j)
    agent=marker("Agent A  |  "+name,mat,3.4-j*.6)
    agent["completion_min"]=row["finish"]
    agent["trace_key"]=key
    for t,x,y,z in trace:
        bounds.append(Vector((x,y,z)))
        agent.location=(x,y,z+3.7+1.1*j)
        agent.keyframe_insert("location",frame=1+t*frames)
    act=agent.animation_data.action
    for fc in act.layers[0].strips[0].channelbags[0].fcurves:
        for k in fc.keyframe_points: k.interpolation="LINEAR"
    scene.timeline_markers.new(label+"  |  arrive",frame=round(1+row["finish"]*frames))
    for ev in row["events"]:
        if ev["required"] is None:
            for tm in ("arrival","departure"):
                scene.timeline_markers.new(label+"  |  "+row["label"]+"  |  "+tm,
                                            frame=round(1+ev[tm]*frames))
scene.frame_end=math.ceil(1+frames*duration)
scene.timeline_markers.new("Budget",frame=scene.frame_end)
scene["minutes_to_frames"]=frames
scene["references"]=data["source"]
scene["playback"]="Blue before / orange edited. 1.5 seconds per simulated minute. Marker heights offset for visibility."
scene.frame_set(1)
cam=bpy.data.cameras.new("Style comparison")
camera=bpy.data.objects.new("Style comparison",cam)
layer.objects.link(camera)
scene.camera=camera
cam.type="ORTHO"
center=Vector([(min(v[i] for v in bounds)+max(v[i] for v in bounds))/2 for i in range(3)])
camera.location=center+Vector((0,-145,460))
camera.rotation_euler=(center-camera.location).to_track_quat("-Z","Y").to_euler()
cam.ortho_scale=max(135.,max((v-center).length for v in bounds)*3.6)
cam.clip_end=2000.
scene.render.resolution_x=1440
scene.render.resolution_y=1080
scene.render.resolution_percentage=100
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=="VIEW_3D":
            space=area.spaces.active
            space.shading.type="SOLID"
            space.shading.color_type="MATERIAL"
            space.overlay.show_overlays=False
            space.region_3d.view_perspective="CAMERA"
            space.region_3d.view_camera_zoom=0.
            space.clip_end=3000.
bpy.ops.wm.save_as_mainfile(filepath=str(out.resolve()),copy=True)
bpy.ops.wm.open_mainfile(filepath=str(out.resolve()),load_ui=False)
scene=bpy.context.scene
for agent in bpy.data.collections["18  |  Behaviour transfer"].objects:
    if "trace_key" not in agent: continue
    row=runs[agent["trace_key"]]
    for t,x,y,z in row["trace"]:
        f=1+t*frames
        scene.frame_set(int(f),subframe=f%1.)
        assert math.hypot(agent.location.x-x,agent.location.y-y)<.01,(agent.name,t,x,y)
print("NEON replay verified",scene.frame_end,"frames",str(out))
