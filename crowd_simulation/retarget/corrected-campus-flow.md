# Trajectory inference on the corrected Sabancı campus

Open **Generate a campus trajectory** in the trainer, choose the start, goal, congestion strength and seed, and press **Generate trajectory**. Each press samples a new route using those inputs. Repeating a seed and event on the same device reproduces the choice. After a runtime restart, run the setup cell and the controls cell. The setup includes the trained weights. The optional training cell reproduces the benchmark on a GPU. [Live notebook](https://colab.research.google.com/drive/1I2PZNnLFpjeBVnweUiUtKvBsO0EotL-E#scrollTo=vLLyYA0DKFn3) · [Local notebook](../../output/scene-flow/Trajectory_prediction_trainer.ipynb)

## How a director event becomes a path

The caller supplies an agent’s current position and destination in Blender world metres. A pair of shortest-path trees gives up to four alternatives along edges of the corrected scene’s walkmesh. An interior endpoint connects to a vertex of its containing triangle. A start and goal in the same triangle can connect directly. Off-mesh locations and disconnected trips return an error.

The small flow model generates a 20-waypoint XY proposal. It learns a route score from detour length, distance travelled inside the event disk and event strength. An eight-step flow transports Gaussian waypoint noise toward the possible routes with these learned weights. The execution layer selects the closest candidate at equal fractions of path length and returns all its vertices in XYZ. The scene’s outdoor mesh has one elevation, 0.20 m. Stairs, floor changes, collision avoidance, pedestrian speed and queue service require additional simulation inputs. [Model](scene_flow.py) · [Scene geometry](scene_routes.py)

Luna can pass a congestion event to the simulator as shown below. The simulator calls `predict` for affected agents using their current XY and existing goal. A change in congestion strength can reuse the route bank for the same endpoints. A moving agent needs a bank from its new position. This experiment exercises the event with a deterministic input. Connecting the Luna API and scheduling events across agents remain integration work.

```json
{"type":"congestion","center_xy":[-104.996544,-27.643515],"radius_m":16,"strength":1.0}
```

The Blender replay follows one agent from Main Gate toward Engineering. A congestion event arrives one quarter of the way into its planned trip. With the same remaining origin, goal and seed, the ordinary route travels 32 m through the disk. The replanned route travels 0 m through it and increases the remaining walk from 582 m to 808 m. In the Blender file, collection `15_Flow_Trajectories` contains the travelled prefix, ordinary route, replanned route and event boundary. The display curves are lifted slightly for visibility. The JSON preserves the surface elevation. [Blender scene](../../output/scene-flow/Sabanci_Campus_Flow_Replay.blend) · [XYZ replay](../../output/scene-flow/gate-engineering.json)

## What the L4 benchmark measured

The training targets are synthetic walks sampled from the corrected scene under a declared route-choice policy. The policy favors short paths and penalizes distance inside a congestion zone. One ordinary condition and three congestion conditions share each trip’s endpoints and candidate routes. The 512 training, 64 validation and 96 test trips are disjoint by unordered origin–destination pair. All splits share the campus. Validation selected eight integration steps from three, five and eight. The frozen baseline is the released 2D campus checkpoint, transferred using a reflected Y axis and one distance scale fitted on training origins and goals. Both models use the same candidates and final projection. Only the new model consumes the congestion event.

| Held-out measure | Scene flow | Existing campus DDIM |
|---|---:|---:|
| Trainable parameters | 2,593 | 32,676 |
| Model steps per draw | 8 | 16 |
| Route-choice total variation distance, all conditions | 0.072 | 0.248 |
| Ordinary / congestion conditions | 0.079 / 0.070 | 0.174 / 0.272 |
| Mean distance between raw and selected route waypoints | 0.067 m | 12.98 m |
| Single draw with cached input tensors, L4 median / p95 | 2.78 / 2.83 ms | 13.09 / 18.11 ms |
| Sampled raw / executed points on the outdoor mesh, CPU audit | 64.5% / 100% | 30.3% / 100% |

Total variation measures the difference between the predicted and target route-choice probabilities. Zero means an exact match. The L4 drew 64 routes per condition, or 24,576 per model. The paired improvement in mean total variation was 0.175 with a 95% interval of 0.152–0.199 from resampling test trips. Uniform choice scored 0.360 and always choosing the shortest path scored 0.464. Directly evaluating the known synthetic policy yields zero distribution error by construction. Use that policy when the desired behavior is exactly the hand-written rule. These experiments establish event response and execution speed. Predictive accuracy for human route choices needs independent observed walks. [Full L4 results](models/corrected-campus-flow-benchmark.json)

The CPU geometry audit sampled 64 positions along each raw and executed polyline, using one draw for the first full-strength event on all 96 test trips. The raw waypoint-error metric compares sampled waypoints and can miss shortcuts between them. Execution uses the full edge path. Every training and evaluation candidate was checked against the triangle-edge graph. On the local CPU, 100 warmed single-agent calls for the replay took **1.69 ms p95** with cached routes and **11.22 ms p95** including a fresh route search. Those times include scenario features, sampling, route selection and conversion to XYZ. Crowd throughput, queuing delays and rendering frame time were outside this measurement. [Surface audit](scene_surface_audit.py) · [Local timing and replay](scene_flow_demo.py)

## CPU comparison on held-out trips

On an Intel Core i5-12400F with one PyTorch thread, each model made 384 timed single-agent predictions per condition across 96 held-out trips. A full replan returned an executable XYZ path in a median of **12.38 ms** for the flow model and **15.47 ms** for the existing DDIM. Finding candidate routes on the walkmesh accounted for most of the elapsed time for both models. [CPU measurements](../../output/scene-flow/cpu-comparison.json)

| CPU time per agent, median / p95 | Scene flow | Existing campus DDIM |
|---|---:|---:|
| Sample and select a path with model inputs prepared | 1.01 / 1.61 ms | 4.22 / 6.58 ms |
| Return XYZ with candidate routes cached | 1.85 / 3.00 ms | 4.76 / 6.95 ms |
| Return XYZ with a fresh route search | 12.38 / 17.63 ms | 15.47 / 21.32 ms |

Across 24,576 CPU draws per model, route-choice total variation against the synthetic policy was **0.071** for the flow model and **0.244** for DDIM. Lower values indicate closer agreement with that policy. [CPU measurements](../../output/scene-flow/cpu-comparison.json)

## Run locally

From the repository root, run the following commands with NumPy, SciPy and PyTorch installed. The first uses the downloaded L4 checkpoint. The last two reproduce the synthetic data and training comparison. The second command produces a fresh prediction for the mid-trip world position used in the replay.

```powershell
python -m crowd_simulation.retarget.scene_flow_demo output/scene-flow/gate-engineering.json
python -m crowd_simulation.retarget.scene_flow --start -246.47325134277344 -18.853572845458984 --goal 106.34419250488281 -119.23200225830078 --center -104.996544 -27.643515 --radius 16 --strength 1 --seed 73 --output output/scene-flow/trajectory.json
python -m crowd_simulation.retarget.scene_training_data output/scene-flow/data.npz
python -m crowd_simulation.retarget.train_scene_flow output/scene-flow/data.npz output/scene-flow/retrained --device cuda
```

Read `trajectory_xyz` for the executable path. Use `raw_xyz` to inspect the learned proposal. The checked-in mesh is exported from `Sabanci_Campus_Layout_Corrected.blend`. Its coordinate and triangle hash is checked when the model loads. [Mesh exporter](export_blender_walkmesh.py) · [Trained weights](models/corrected-campus-flow.pt)
