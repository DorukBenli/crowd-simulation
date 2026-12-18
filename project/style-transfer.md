# Can we transfer a routine's style to a different trip?

**Pilot design · 18 December 2026** · [Project decisions](status.md) · [Earlier experiments](implementation-report.md)

Imagine two agents with the same class ending, the same next destination and 40 minutes between obligations. One usually arrives early. The other tends to make an intermediate stop when there is time. Can we learn that difference from examples on other routes, reproduce it here, and make both agents go directly when the time budget shrinks?

The example uses authored obligations. In recorded data, two stable visits can serve as anchors. The time between them is an observation interval. It does not establish that a person had an appointment or freely chose how to spend that interval.

## What the data can teach

Keep the known place names, coordinates and building identities in the campus map. A Wi-Fi association locates a device approximately in space and time. The mapped position belongs to a place or access point. The wearer could be stationary while the device changes access points. Do not supervise walking velocity, exact turns or gait by differentiating those coordinates.

| Element | What stays fixed | What can change |
| --- | --- | --- |
| Task | Required visits, order, return to the same room, time budget | Optional stops and allocation of spare time |
| Scene | Named locations, connectivity, permitted routes and travel constraints | Which feasible alternatives the agent selects |
| Style | Reference examples collected separately from the test trip | Propensity to make a detectable stop, stay longer or revisit a location, conditional on opportunity |
| Animation | Required anchors and a feasible clock | One plausible intervening path and an authored or independently calibrated speed profile |

The [earlier profile test](../reports/behaviour-retargeting.md#device-profiles-and-later-movement) found overlapping device profiles. Treat a reference as evidence about observed routines. Do not label it as personality, occupation or physical walking speed.

## Training objective for the pilot

**Learn how a reference changes behaviour when the opportunity exists.** Start with the probability of an intermediate observed stop. Match examples by endpoint types, time of day, available time, travel cost, feasible alternatives and observation coverage. For each context, estimate the difference between the reference group's stop rate and the population rate. Learn that difference on other routes. A stop near a popular café shared by almost everyone gives little evidence about style.

For example, a reference with a 60% stop rate where comparable trips have a 40% rate shows a 20 percentage point difference. On a new route with a 10% baseline, a simple additive model would predict 30%. Test this against a learned conditional model. When no stop is feasible, disallow it. These are illustrative numbers.

We selected the following loss for the pilot. The weights and the specific estimators below remain open to testing.

`L = L_obs + λ L_style + μ L_time`

**Feasibility comes first.** Keep only schedules that preserve required visits, their order, required returns, connectivity, minimum travel times and explicit deadlines. These checks take the place of separate physical and content penalties. If no schedule qualifies, flag the trip for review before normalising probabilities. A gap between Wi-Fi sessions alone does not establish a deadline.

- **Observations.** Normalize probabilities over all feasible itineraries before using the recorded intermediate visits. Minimize the negative log of the total probability of the observations, summing over possible itineraries and weighting each by how likely it is to produce those observations. Keep unobserved gaps unknown. When a reference is swapped, retain only the required anchors as reconstruction targets. Copying the original optional stops would penalize a successful edit.
- **Style.** Pass generated schedules through the same observation rules. Compare the generated change in stop probability under a style swap with the matched reference difference. For the first pilot, use a squared difference of rates in supported contexts. Later add dwell and return distributions. Exclude contexts with no genuine choice from the style score and report their frequency.
- **Timing.** Penalize departures from preferred time windows and excessive travel time among feasible schedules. Use interval or censored timing where Wi-Fi leaves arrival or departure uncertain. Avoid counting the same timing evidence in both the observation and timing terms.

For example, assume a ten-minute direct walk and a café visit that would extend the trip to 27 minutes. With a 40-minute break, both schedules qualify. With a ten-minute break, only the direct walk qualifies and the trip contributes no style error. With less than ten minutes, neither schedule qualifies. These are illustrative travel times.

For a finite list of candidate schedules, compute expected features by weighting each candidate by its model probability. This permits gradients through the scores even when the detector is discrete. Evaluate sampled schedules separately. With an incomplete list, report how often the correct observed alternative was missing. Keep a separate outcome for observations unsupported by any candidate.

## Where the route matrix, flow model and LoRA fit

Use a sparse origin-destination table. Store feasible path alternatives, travel-time ranges, supported stop sequences and observation counts for each pair. Keep **unobserved**, **disconnected** and **missing map information** distinct. If both endpoints are known, generate plausible paths between them. If the destination is unknown, predict it from the history first. The evaluation must hide future destinations for that second task.

The current [SceneFlow implementation](../crowd_simulation/retarget/scene_flow.py) has 2,593 trainable parameters in a route scorer. It scores detour, exposure and congestion strength. The [training policy](../crowd_simulation/retarget/train_scene_flow.py) is synthetic. The model's integration time describes how noise becomes a path. [Walking speed and queue time](../crowd_simulation/retarget/noon_simulation.py) use a separate clock. The [outdoor mesh](../crowd_simulation/retarget/corrected-campus-flow.md) has a single elevation.

I checked the saved synthetic route bank in `output/scene-flow/data.npz`. On **371 of 512 training pairs**, at least one positive-strength event has a longer valid route with lower exposure than every shortest route. The same holds for 51 of 64 validation pairs. I treated relative detours below 0.000001 as shortest and required an exposure reduction above 0.000001. This supports a synthetic control experiment. It provides no evidence of people's actual route preferences.

First compare explicit route costs, a style-conditioned scorer and full tuning. If reference styles recur across unseen trips, try [low-rank adaptation](https://arxiv.org/abs/2106.09685) on a pretrained sequence model that actually takes visits and elapsed time as inputs. Compare adapters with a style vector and a parameter-matched control. A single adapter trained on all styles without a selector gives no explicit way to request one of them.

## First experiment

1. **Check repeatability before training.** Fit population rates on one device partition's October weeks. For disjoint devices, infer style from earlier trips and predict intermediate stops in the week of 7 November. Select endpoints by a rule fixed before inspecting intermediate stops. Include trips with no intermediate stop and mark insufficient coverage as unknown. Exclude the evaluation origin-destination pair and its reverse from each reference. Reverse the partitions. Count eligible devices, unsupported contexts and possible alternatives. Keep 14 and 21 November as historical comparisons.
2. **Try to explain the effect away.** Compare a context-only model, a matched shuffled reference, the correct reference and a simple device-specific adjustment. Control for timetable, access point density, device behaviour and coverage. Compare probability calibration and Brier score, the mean squared error of predicted probabilities. Use paired whole-device intervals. An effect that disappears after matching weakens the case for style transfer.
3. **Demonstrate control.** On synthetic schedules with known preferences, swap references while holding the task, route options and random draws fixed. Vary time budgets. Measure the change in optional stops, completion of required visits, deadline violations and physically invalid paths. Include trips where only one choice is possible. Show both executions on the same map. A real device has no observed alternative life under another style, so use real data to test repeatability and synthetic data to test controlled changes.

**Decision point.** Advance to a larger model if the correct reference beats the context-only and shuffled controls in both directions on unseen routes and the effect survives coverage controls. If the simple adjustment performs equally well, retain it as the baseline and investigate which additional behaviour warrants an adapter. If overlap is insufficient, report the limitation.

## What might be new

[LoRA-MDM](https://arxiv.org/abs/2503.19557) already adapts human motion style. [Stylized crowd formation](https://doi.org/10.1002/aisy.202300563) already transfers group movement patterns. [TRACE](https://doi.org/10.1145/3774904.3792461) addresses sparse GPS trajectory recovery. [CrowdMirage](https://doi.org/10.1145/3699792) addresses noisy campus Wi-Fi flow extraction. A more specific research claim would be that a reference changes **observable choices on new routes in proportion to the available opportunities**, while the animation obeys spatial and temporal constraints. This is a hypothesis. The literature check does not establish novelty.
