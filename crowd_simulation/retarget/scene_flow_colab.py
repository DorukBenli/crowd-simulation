"""Inference controls for the live Colab notebook."""

import json
from pathlib import Path

import numpy as np
import torch

from .campus_trajectories import resample
from .scene_flow import CHECKPOINT, load_flow, predict
from .scene_routes import SceneGraph


def show_controls(output):
    import ipywidgets as widgets
    import plotly.graph_objects as go
    from IPython.display import display

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    scene = SceneGraph()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    trained = output / CHECKPOINT.name
    model, steps = load_flow(scene, trained if trained.exists() else CHECKPOINT, device=device)
    names = sorted(scene.anchors)
    origin = widgets.Dropdown(options=names, value="ENTRY Main Gate", description="Start")
    goal = widgets.Dropdown(options=names, value="04 Engineering", description="Goal")
    seed = widgets.BoundedIntText(value=73, min=0, max=2**31-1, description="Seed")
    strength = widgets.FloatSlider(value=1, min=0, max=1, step=.1, description="Congestion")
    button = widgets.Button(description="Generate trajectory", button_style="primary")
    view = widgets.Output()

    def generate(_):
        with view:
            view.clear_output(wait=True)
            try:
                start, end = scene.anchors[origin.value], scene.anchors[goal.value]
                bank = scene.world_bank(start, end)
                center = resample(bank[0], 20)[9]
                route = predict(scene, model, steps, start, end, center=center, radius=16,
                                strength=strength.value, seed=seed.value, bank=bank)
                route.update(start=origin.value, goal=goal.value, center_xy=center.tolist(),
                             radius_m=16, strength=strength.value)
                (output / "trajectory.json").write_text(json.dumps(route), encoding="utf8")
                path = np.asarray(route["trajectory_xyz"])
                tri = scene.faces
                fig = go.Figure(go.Mesh3d(x=scene.xy[:, 0], y=scene.xy[:, 1],
                                          z=np.full(len(scene.xy), scene.z), i=tri[:, 0],
                                          j=tri[:, 1], k=tri[:, 2], color="#b2bcc9",
                                          opacity=.65, hoverinfo="skip", name="Outdoor walkmesh"))
                fig.add_scatter3d(x=path[:, 0], y=path[:, 1], z=path[:, 2]+.15,
                                  mode="lines", line=dict(color="#0065a8", width=6), name="Executed path")
                if strength.value:
                    angle = np.linspace(0, 2*np.pi, 97)
                    fig.add_scatter3d(x=center[0]+16*np.cos(angle), y=center[1]+16*np.sin(angle),
                                      z=np.full(len(angle), scene.z+.15), mode="lines",
                                      line=dict(color="#c95620", width=4), name="Congestion zone")
                fig.update_layout(scene_aspectmode="data", margin=dict(l=0, r=0, t=0, b=0),
                                  scene=dict(xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)"))
                print(f"{device.upper()} · {len(path)} XYZ points · route {route['route_index']+1} of {len(bank)}")
                print(f"Saved {output / 'trajectory.json'}")
                fig.show()
            except ValueError as exc:
                print(str(exc))

    button.on_click(generate)
    display(widgets.VBox([widgets.HBox([origin, goal]), widgets.HBox([strength, seed]), button, view]))
    generate(None)
