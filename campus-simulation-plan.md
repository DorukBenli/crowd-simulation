# Campus crowd simulation with Wi-Fi routines, diffusion and a scenario director

**Recommendation.** Use Wi-Fi routines to choose where agents go and when. Use Luna to translate scenario requests into changes to the environment. Use diffusion to propose paths between each agent’s current position and its next destination. Execute those paths on the corrected Blender campus, where door capacity, walking speed and interactions determine arrival and waiting times. Build this loop with the existing checkpoint before increasing model size.

## 1. What trained the diffusion model, and how should we improve it?

The current checkpoint has two training stages. Neither stage uses the extracted Sabancı group movements.

| Stage | Training signal | What the model learns |
| --- | --- | --- |
| Pedestrian pretraining | 12,879 nonoverlapping windows from 42 HERMES corridor and corner recordings. Each window has 20 measured XY positions over 7.6 seconds. | The shape of short pedestrian paths between supplied endpoints. T-junction recordings were held out. |
| Campus fine-tuning | For 192 endpoint pairs, the campus graph generated 767 routes. Including reverse directions gave 1,534 examples. Each example has 20 positions sampled at equal distances along the route and a shortest-route guide. | How feasible campus routes deviate from the guide. The synthetic examples contain no measurements of campus branch preference, speed or waiting time. |

For **path geometry**, this training signal is more appropriate than treating an AP handoff as a measured walk. Two five-minute Wi-Fi observations can place a device near different buildings while leaving the pavement, intervening stops and walking speed unknown. For **routine choice and timing**, the Wi-Fi motifs supply information the graph lacks. A *classroom → café → classroom* motif preserves the return visit and a joint sample of dwell times. A candidate group event can supply a shared place and time window, with uncertainty about whether the devices’ owners walked together. [Training code](crowd_simulation/retarget/campus_diffusion.py) · [Motif library](crowd_simulation/retarget/motif_library.py)

The existing experiments set the baseline. On 32 fresh campus endpoint pairs, **45.2% of points sampled along the guided raw curves fell on paving**. After projection onto a legal graph route, **512 of 512 executed walks stayed on paving**. On the two-branch meeting task, deadline-aware graph routing and deadline-aware diffusion each met **139 of 192 appointments**. Route diversity is demonstrated. A timing advantage over graph routing remains an open question. [Campus route results](reports/behaviour-retargeting.md#campus-wide-map-conditioned-diffusion) · [Meeting experiment](reports/behaviour-retargeting.md#wi-7-diffusion-pilot)

I would improve training in this order:

1. **Connect motifs to agent schedules.** Sample the place sequence, weekday and timing vector together, then bind the slots to reachable destinations. The synthetic WI-3 library supports this development now. Historical campus training remains subject to the WI-1 data-use decision. [Governance record](research/wi-1/governance.md)
2. **Measure a fork where route choice matters.** With the appropriate approval, collect independently timestamped walks down both branches, including several group sizes and some waiting. Keep entire walks and participants together when splitting the data. Test branch choice and travel time on the held-out walks.
3. **Compare two small denoisers.** The current campus network has two hidden layers of width 128 and 32,676 parameters. With the same inputs and outputs, width 192 gives 61,284 parameters. Train matching-width pretraining and campus stages. Compare them with identical data splits, examples and seeds. In a separate comparison, add heading and local density to the existing map guide. This distinguishes a gain from more parameters from a gain from better observations. [Model architecture](crowd_simulation/retarget/trajectory_diffusion.py) · [Rempe et al., *Trace and Pace*](https://nv-tlabs.github.io/trace-pace/)

## 2. How should Luna and diffusion run the simulation?

Use the API model as an **event-driven scenario director**. The first version can use a pretrained mini LLM without fine-tuning it. The repository’s `gpt-6-luna` adapter already supports validated structured responses, caching and bounded retries for behavior summaries. Scenario control would extend that approach with a small set of permitted environment commands. [Existing API workflow](implementation/social-behavior-library/LIBRARY.md)

| Component | Decision it owns | When it runs |
| --- | --- | --- |
| Routine and destination planner | Select the next activity, goal, group roster and timing window. | At day creation or when a scenario event changes an agent’s goal. |
| Luna scenario director | Translate an instruction into a bounded event with a location, start time and duration, such as closing one entrance for five minutes. | On a user instruction or a scenario trigger. |
| Graph and diffusion | Build feasible alternatives between the current position and goal, then sample and select a route. | At departure or when the remaining route becomes unusable or materially slower. |
| Crowd execution | Advance the clock, handle queues and local collision avoidance, and record actual arrivals, departures and waits. | Every simulation step, locally. |

**Example: a lunchtime queue.** Release two classes at noon and temporarily reduce service capacity at one café entrance. Agents retain their sampled lunch goals. If arrivals exceed service capacity, a queue forms. Agents already there can wait, while agents farther away can reconsider another entrance. The queue length and waiting time are simulation outputs. A hand-authored preset and a Luna request should produce the same event format so that either can run without retraining diffusion.

**Inference from any point.** The Python runner accepts two distinct, connected walkable pixels on its fitted map. The HTML demo precomputes alternatives for a small landmark menu. An arbitrary valid click on the same network requires a new route guide. For an agent already moving, preserve the executed prefix, current position, heading, speed and group commitments, then regenerate the remaining segment. The current checkpoint lacks velocity and neighbor conditioning, which makes smooth continuation a useful fine-tuning task. [Route generator](crowd_simulation/retarget/campus_trajectories.py) · [Viewer builder](crowd_simulation/retarget/destination_viewer.py)

The viewer’s destination ranking is a separate operation. It supplies three candidate destinations, samples paths to each, and scores proximity to one last-seen point. Autonomous agents can choose goals from their schedules. A destination *forecasting* experiment would instead predict the next building from past observations and score it against the next observed building.

## 3. How do trajectories run on the corrected Blender campus?

Use `Sabanci_Campus_Layout_Corrected.blend` as the authority for walkability. The inspected scene uses metric units at scale 1.0. Its `11_Destinations` collection contains 17 markers, and it includes a mesh named `WALKMESH | revised outdoor circulation draft`. The Main Gate marker is at approximately **(−313.72, −184.81, 0.20) m** and Engineering at **(106.34, −119.23, 0.20) m**.

The scene and its `LAYOUT_README.txt`, `Layout_Validation.json` and `Layout_Crowd_Destinations.json` are in the workstation folder:

```text
C:\Users\User\Documents\Codex\2026-10-17\new-chat\outputs\
```

The corrected layout moves several buildings and revises their approaches. Several destination markers share a draft ground elevation of 0.20 m. A single image-to-world transform could send an old pixel route through a moved building or across steps at constant height. The integration should proceed as follows:

1. **Bake and check the navigation mesh.** Include agent clearance, building and furniture obstacles, ramps, stairs and entrances. Snap destination markers to reachable surfaces. Start with Main Gate → Engineering, Engineering → Library, and Library → Arts and Social Sciences. Check wall clearance, connectivity and elevation continuity.
2. **Run graph-only walks in scene coordinates.** This gives an executable 3D baseline. Keep the current checkpoint’s map-hash check, since its weights were fitted on the previous 2D walkway mask.
3. **Evaluate diffusion on scene-native guides.** Generate guides on the corrected mesh, test or fine-tune a scene-specific checkpoint, and project the chosen route onto traversable faces. Recover height and surface normal from those faces. Apply speed, waits and group coordination on the simulation clock.
4. **Drive the Blender character from a timestamped track.** Export agent ID, time, XYZ position, heading and activity. Animate the character root along that track and switch between walking and idle using realised speed. Five seconds spent in a queue should appear as five seconds of standing in the replay.

## 4. How should we evaluate the simulation?

The project asks whether learned routines transfer to an unseen place and whether those routines retain their timing and group structure after agents physically travel. The first five experiments come from the research plan. The sixth isolates the contribution of the proposed scenario director. [Research Plan v2](Behaviour_Retargeting_Research_Plan_v2.docx) · [Implementation Specification](Behaviour_Retargeting_Implementation_Spec.docx) · [WI-0 Literature and Novelty Assessment](WI-0_Literature_Sweep_Novelty_Assessment.docx) · [Work-item checklist](behaviour-retargeting-todo.md)

| Experiment | Design and measurements | Relevant literature |
| --- | --- | --- |
| **E1 · Held-out building** | Train on population A outside one building and evaluate on B inside it, then swap populations. Compare the full method with a calibrated timetable, Markov schedules, LLM agendas, Nomad-style transfer and an oracle trained inside the region. Score motif-shape divergence, censor-aware dwell distance, origin–destination flow and occupancy timing. | [Wang et al., *Nomad*](https://arxiv.org/abs/2610.02033) gives a relative-transition transfer baseline. |
| **E2 · Week-to-week stability** | Fit on rolling three-, four- and five-week windows. Compare simulation-to-real distance against the distance between two real weeks. Bootstrap whole pseudo-person histories to account for repeated visits by one identity. | [Santos et al., *When Plausible Is Not Realistic*](https://arxiv.org/abs/2606.13835) motivates validation against empirical mobility and real-sample variability. |
| **E3 · External campus** | At UPC, compare simulated occupancy with counts at the actual AP observation times. At IIIT-Delhi, use the ten-minute building counts. Report occupancy error, peak-time error and weekday-profile distance for direct transfer and the declared calibration variant. These datasets supply aggregate evidence. | [Chen et al., *CrowdMirage*](https://doi.org/10.1145/3699792) provides a campus Wi-Fi precedent for occupancy and flow evaluation. |
| **E4 · Physical execution** | Give graph-only routing, the current model and the wider model identical schedules and seeds. Test 0.5×, 1×, 2× and 4× population. Measure late arrivals, lost dwell, route-order and roster violations, collisions per agent-hour, off-mesh segments, queue waits and frame time. On independently tracked walks, also score branch choice, travel time and trajectory error. | [Rempe et al., *Trace and Pace*](https://nv-tlabs.github.io/trace-pace/) for controlled movement; [Seyfried et al., *New Insights into Pedestrian Flow Through Bottlenecks*](https://pubsonline.informs.org/doi/10.1287/trsc.1090.0263) for measured crowd flow. |
| **E5 · Perceived realism** | Render matched clips for two observed-week-derived conditions, retargeted routines, timetable schedules and LLM agendas. Keep cameras, characters and lighting fixed. In ABX trials, viewers decide whether X matches A or B. Collect believability ratings separately. Use observed-week versus observed-week discrimination as the reference and preregister an equivalence margin. | [Panayiotou et al., *Gen-C*](https://arxiv.org/abs/2504.01924) is a generative crowd-authoring comparison. The [E5 application draft](research/wi-1/e5-application.md) covers the proposed participant procedure. |
| **Scenario director · Paired test** | Express the same closure, class release and service slowdown as a hand-authored event and a Luna request. Measure event validity, the intended effect, disruption to unaffected agents, replanning latency and repeatability. Replay the accepted event log with fixed seeds to isolate execution variability. | [Singh et al., *SteerBench*](https://ics-websites.science.uu.nl/docs/vakken/mcrws/papers_new/Singh%20et%20al%20-%202009%20-%20SteerBench.pdf) gives a precedent for controlled steering scenarios. |

For **E1**, the proposed decision rule is to close at least half the gap between the best eligible baseline and the oracle, with a bootstrap lower bound above zero, and to outperform the calibrated timetable. Freeze the rule before confirmatory testing. For **E4**, report raw diffusion curves and executed trajectories separately. Projection can make every executed walk legal even if the underlying generator frequently crosses obstacles. [Scoring implementation](crowd_simulation/retarget/pilot_score.py) · [Work items WI-8 and WI-9](behaviour-retargeting-todo.md#wi-8--build-the-common-evaluation-and-freeze-the-protocol)

## First milestone

Run one noon class release on the corrected 3D campus with two destinations, one capacity-limited entrance and one alternative route. Give graph-only and diffusion-assisted agents the same schedules, event and simulation seeds. Compare **queue length over time, arrival lateness and retained group dwell time**, then inspect the corresponding Blender replay. This tests the geometry, scenario interface and practical value of diffusion before committing to a larger training run.
