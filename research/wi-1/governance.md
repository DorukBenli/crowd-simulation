# WI-1 data governance and release record

**Decision as of 2 December 2026.** The project owner selected synthetic histories for the WI-3 freeze. Permission for new analysis of the Sabancı histories, publication of campus-derived motifs, and showing campus-derived clips to participants remains unverified. No original approval or written secondary-use decision was identified in the project records reviewed. The institutional decision fields below remain open.

## Which study used the logs?

Orman, Türe, Balcısoy and Boz published *Finding proper time intervals for dynamic network extraction* in 2021. Section 4.1 describes 137 days of Sabancı IT logs from autumn 2016–17 and reports that each MAC address was replaced with a unique identifier. The dates, fields and location make this a plausible source for the local export. The paper does not identify this file by checksum or transfer record, specify the upstream key or lookup arrangement, or document permission for this project to release derived routines. The preprint was posted in 2022. [Sabancı publication record](https://research.sabanciuniv.edu/id/eprint/41531/) · [Authors’ methods, §4.1](https://arxiv.org/pdf/2206.12678#page=8)

The local extractor takes the first 16 hexadecimal characters of unkeyed SHA-256 over each input identifier and adds a device or AP prefix. The device catalog preserves a lexical rank and the AP catalog preserves the original router name. Compatible inputs reproduce the same labels. The WI-2 map adds links between devices and pseudo-persons. These are linkable research records. The code uses no secret for this transformation. Upstream lookup-table existence, custody, retention and destruction remain unknown. [Extractor](../../implementation/crowd-simulation-group-graph/export_dataset.py) · [WI-2 map](../../crowd_simulation/retarget/identity.py)

## Access and retention inventory

File-system metadata checked on 2 December 2026 shows inherited Windows Modify access for the local Users group on the source CSV, extraction directory and retarget output directory. The workstation account, Administrators and SYSTEM have Full Control. Additional inherited principals are unresolved. These entries describe technical access. The approved researcher roster, backup access and account membership are unverified. A second CSV with the same filename and byte count exists in the workstation's separate thesis folder. Its contents and access list were not compared. The review used code, documentation and file metadata and made no changes to campus records or permissions.

| Asset and location | What a reader could learn | Intended access and retention disposition |
| --- | --- | --- |
| Source CSV in `data/` and possible second copy | Persistent device, router, connection and disconnection times, OS and traffic rate | Custodian and named researchers covered by the decision. The existing retention period for both copies and backups is unknown. Custodian to identify the authoritative copy, permitted locations and expiry. |
| Weekly observation fragments, dictionaries and five-minute states under `output/extraction/` | Minute-level source times, row references, named APs, longitudinal device occupancy and unknown intervals | Approved analysts in custodian-designated storage. Proposed end of working-copy retention is completion of independent reproduction or the earlier authorised expiry. |
| Device profiles, WI-2 mappings, population split, group evidence and legacy catalogs | Cross-device linkage, inferred routines, rosters, locations, intervals and timing examples | Same restricted working-copy schedule as the extracts. Include caches, old fits and any exported viewer with individual paths in the disposition review. |
| WI-3 internal day templates, group events, estimates and manifest | Identity and date, ordered places, detector rosters, member references and input or region provenance | Named analysts working on fitting, binding and verification. Remove study copies and temporary exports at the approved closeout. Destruction and backup expiry require custodian confirmation. |
| WI-3 candidate aggregate and proposed public scores | Short typed motifs, support counts, coarse joint timing samples, fold-level summaries | Restricted review until a publication decision specifies which outputs it covers. Any authorised public copy can persist in archives and downloads. Keep a release version and checksum. |
| Campus maps, geometry, AP-to-place tables, schedules and renderings | Named spaces, access-point coverage, simulated or observed-derived occupancy | AP joins stay with the internal templates. Maps, clips and released scene descriptors follow the rights recorded in the [licence register](licences.md). Retain licensed source versions for the period allowed by their terms. |
| UPC and I-BLEND counts, coverage files and calendars | Aggregate observations by AP or building | Analysis and redistribution under the recorded public terms. Preserve version and source citations with the reproducibility archive. |
| Synthetic fixture, synthetic fold outputs and validation tests | Invented identities and routes, a planted duplicate, expected counts and hashes | Available for software verification independently of the historical logs. The fixture can be regenerated on demand. |
| E5 contact details, consent and task responses | Participation, choices, presentation order and optional experience categories | Future collection only under the separate study decision. Proposed access and retention are in the [E5 application draft](e5-application.md). |

For existing restricted materials, the end points above are proposals. The custodian must supply the actual retention periods, backup cycle, named access group and disposition owner. Once supplied, reconcile the inventory and inherited permissions against that decision before campus processing. Record completed return or deletion in the restricted institutional file. No deletion is recorded here.

## Decision request for the data custodian and ethics office

**Draft for the project lead to send.** We are studying whether recurring campus location sequences and their timing transfer to another building. We propose to use the autumn 2016–17 Sabancı association export, infer linked devices, fit five-minute stays and candidate groups, and compare aggregate predictions on held-out populations. Please identify the original collection approval or applicable determination and its scope. Please identify the custodian and document your decision separately for each proposed use.

| Decision needed | Record in the restricted institutional file |
| --- | --- |
| Source and identifiers | Confirm whether this CSV derives from the collection described in the 2021 paper, using the existing extraction manifest's source hash or a transfer record. Describe identifier assignment, whether a lookup or secret survives, who controls it, and whether this analysis requires fresh project-specific identifiers. The team needs the custody decision, not the key material. |
| Internal secondary analysis | Permit, limit or decline device linking, routine mining, group inference, held-out validation and internal reproduction. Specify people, approved environment, copies and backups, retention or return date, expiry, and conditions. |
| Publication and participant viewing | Decide separately on numerical tables, aggregate timing-vector exports, maps and rendered real-week clips. Record any minimum-cell, sampling, masking or stimulus restrictions. |
| Review route and amendment | Supply the signed decision reference, issuing authority, date and applicable amendment or exemption reference. If the original scope excludes a proposed use, request the necessary amendment or narrow the use to the written scope. |

If the custodian requires re-keying, they should create the study identifiers in the approved environment and control any crosswalk or secret separately. Rebuild device-dependent state catalogs, group maps, A/B partitions, fold libraries and manifests from the newly keyed inputs. Reconcile counts and document split changes, version, authorised retention or retirement of prior copies, and the migration sign-off. The decision on whether migration is needed is pending. Sabancı’s Project Development Office coordinates the research ethics committee process. [Institutional review route](https://www.sabanciuniv.edu/en/research-projects-development-office)

## Draft ethics and data-availability statement

Campus Wi-Fi associations describe device connections to coverage areas. The inferred identities may join multiple devices, and a shared access point can produce a candidate group even when people do not interact. Operation names used in simulation come from authored rules. We report the source, resolution and uncertainty of these signals. The WI-3 implementation and reported freeze checks use synthetic histories. The institutional scope for the historical Sabancı export remains unverified.

The software can regenerate the synthetic extraction, fit the identity map, rebuild the five demonstration libraries and validate their aggregate files. Reproducing results derived from campus records requires authorised access to the original sessions or the designated weekly extraction and training map. The release candidate contains only two- to four-stay typed motifs with support from at least 20 distinct pseudo-person-days, five pseudo-persons and three dates. It retains up to 128 joint timing samples per motif on a five-minute grid. Internal device keys, AP identifiers, dated day templates, rosters and member references are excluded. These support floors apply to each motif as a whole. A rare timing vector or a combination of overlapping releases may still disclose information. Publication of campus-derived candidates remains subject to the recorded custodian decision. [Miner and validator](../../crowd_simulation/retarget/motif_library.py) · [Public dataset terms](licences.md)

## Reproduce the release check

The freeze runs the closed-schema validator before writing each candidate. To check a saved candidate, pass its `aggregate/motifs.json` to the read-only command. It checks every nested field, the support counts and five-minute grid, and rejects duplicate JSON keys. Its scope is the individual file. The internal directory and full fold bundle contain restricted fields. The miner counts support from the source days. A file-only check can verify the declared counts and their consistency, while the synthetic integration test independently recomputes support.

```powershell
$fixture = python -m crowd_simulation.retarget.freeze_motifs --synthetic --fold E3-full --output output/wi1-check | ConvertFrom-Json
$bundle = Join-Path 'output/wi1-check/E3-full' $fixture.'E3-full'.manifest_sha256
python -m crowd_simulation.retarget.validate_motif_export (Join-Path $bundle 'aggregate/motifs.json')
python -m unittest crowd_simulation.retarget.tests.test_freeze_motifs crowd_simulation.retarget.tests.test_validate_motif_export
```

Both test modules passed locally on 2 December 2026 and the saved synthetic E3 file passed with 18 motifs. The repository workflow runs them on pushes and pull requests. Hosted execution for this working-tree change is unverified. [CI workflow](../../.github/workflows/wi3-motifs.yml)
