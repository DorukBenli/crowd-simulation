# Student reading assignment · What does a crowd animation show?

Our project asks whether routines inferred from campus Wi-Fi retain their visit order, time spent at each stop and group membership when simulated in a new building. Your job is to find out how earlier papers support claims about crowd behaviour. Use your CS background to trace each method from input to output, and your visual arts background to examine what a reader can infer from the authors’ figures.

## Your first week

**At kickoff (20 minutes).** Read the opening table of the project report together, then look at its café → stairs → café example. The Wi-Fi logs tell us when a device was associated with an access point. “Stairs” is the label of its coverage area. A simulator would have to choose the walking path and animate the person. Talk through which parts of that scene come from a measurement, which are inferred, and which a designer supplies. [Project overview](reports/behaviour-retargeting.md) · [Timing pilot](reports/behaviour-retargeting.md#timing-pilot)

**Your question to own.** Suppose one member of a simulated group reaches a café five minutes late. What would a reader need to see or measure to tell whether the meeting started on time? Your reading will help the team choose a figure and a measurement for the animation experiment.

**Before the first reading review.** Read Gen-C, the first paper below. Bring one page with an annotated panel or your own sketch of Figure 3, a short caption explaining what the authors measured, the figure or table that supports your caption, and one question the evidence leaves open. The brief, the report and the public paper are enough to get started. At kickoff, agree with your supervisor on a review date and where to share your notes.

**At the review (15 minutes).** Walk your supervisor through the figure in your own words. Check one claim against the paper together, then agree on one question to carry into the other three readings.

## Read in this order

1. **Gen-C — Panayiotou, Charalambous and Karamouzas.** Start with §§4.1–4.2 and Figure 3. Follow one agent through the scenario graph. What does a node represent? How is time represented there? Use §8 to find how the authors choose action durations for playback. Then compare the station-video check in §4.1, the campus row of Table 4, and the participant task in §7.4. Which materials did the authors compare in each case? Which results speak to interaction structure, and what would you still need to establish realistic dwell times? [Gen-C, full text](https://arxiv.org/html/2504.01924v4)

2. **Interactive Inverse Spatio-Temporal Crowd Motion Design — Mathew, Benes and Aliaga.** Read Figure 1 panel by panel and §5.1. Identify the sketch, video frame, simulated crossing and retargeted crossing. Record the times shown, one motion property the designer transfers and one choice the designer makes for the new layout. Write a two-sentence caption in your own words explaining exactly what this figure demonstrates. [Authors’ paper](https://www.cs.purdue.edu/cgvlab/www/resources/papers/Mathew-2020-Interactive_Inverse_Spatio-Temporal_Crowd_Motion_Design.pdf)

3. **Practical Simulation of Virtual Crowds Using Points of Interest — Pouke et al.** Follow a Wi-Fi observation through the construction of the reference pedestrian footprint. In §4.2 and Table 3, find the location and years used for fitting and testing, then extract the whole-map error for the weighted and random models. Explain how the authors obtain the walking paths between observed locations. What may still be ambiguous even when the two footprint maps agree? [Authors’ paper](https://ubicomp.oulu.fi/files/ceus16.pdf)

4. **Nomad — Wang et al.** Read §§3.2–3.3 and §4.1, then choose one source–target city pair and one metric in Table 1. List the information available from the new city when generating a route, and the observations used later to score it. Record the paper’s result and a competing method’s result on that same metric. If the destination were a campus building, which of our questions about rooms, time spent or meetings would that metric answer? [Nomad, full text](https://arxiv.org/html/2610.02033v1)

## Bring to the second reading review

Bring **one comparison table and a half-page recommendation**. Use one row per core paper. Give the paper version and link, source of behaviour, unit and time scale, target information, output shown, comparison used for validation, one result with a figure/table/section locator, and one open question. For visual results, identify the relevant panels and what changes between them. When a quantity is unreported, record where you looked.

In the recommendation, pick one existing figure to learn from. Explain which claim it supports and propose one comparison a reader would need to judge whether a simulated group kept its planned meeting time. The handoff is complete when a teammate can use your locators to check each row and tell which conclusions are the authors’ and which are yours. Use the project’s review to cross-check your notes after your first pass. [WI-0 evidence matrix](reports/behaviour-retargeting.md#evidence-matrix)

**One original research task.** Follow one reference from Gen-C, or a later paper that cites it, looking for an experiment that measures how much an agent’s stay or a group’s meeting time changes when a schedule is executed. Record the citation path and the figure, table or passage closest to that question. If it measures something else, name the actual quantity. Add a short note on whether this changes a comparison in our project. A documented search that turns up no such measurement is a valid result.

**Optional follow-up.** Choose one if time allows. For campus sensing, read CrowdPuppetry §§4.3 and 4.5 and the discussion on p. 24. Follow one building-to-building flow count into a displayed trip and explain how the authors evaluate it. For perception, read Webster and Amos §§3–4. Compare their two observer tasks and identify a result that changes how you would phrase a question about realism. [CrowdPuppetry, authors’ paper and video listing](https://sites.google.com/site/yangdingqi/home/publication) · [A Turing Test for Crowds, full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC7428261/)
