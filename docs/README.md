# Documentation index

Organised by the question you bring. Step numbers (2.0a, 3.1f, …) are historical delivery labels and are not unique across tracks; module and schema versions are the stable identifiers.

## Start here

- [Product and science roadmap](PRODUCT_AND_SCIENCE_ROADMAP.md): positioning, users, phases, status of each phase and next steps (shortened 5 November 2026; the full version with the dated log of every step, and the 10 October version, are in history/).
- [Reviewer's checklist](REVIEWER_CHECKLIST.md): the questions an FDA clinical pharmacology reviewer asks (renal 2024, hepatic draft 2026, ICH M15), self-scored against the lenalidomide workflow (19 answered, 8 partly, 2 gaps after the AI review of 10 November), with the gaps ranked.
- [Status by drug](STATUS_BY_DRUG.md): for each drug, in plain language, what the platform has, what was checked, what is known to be wrong and what is missing.
- [Repository checkpoint](REPOSITORY_CHECKPOINT.md): the latest software verification (20 November 2026, covering batches 21 to 24), findings and remaining gates. [Record](verification/repository_checkpoint_2026-11-20.json); earlier checkpoints, including 16 November's with what was lost with batch 14, in [history](history/).
- [AI review of the lenalidomide work](reviews/2026-11_fable_review.md) (10 November 2026): 29 findings and how each was handled. Not an independent review.
- [Evidence connections plan](EVIDENCE_CONNECTIONS_PLAN.md) (11 November 2026): the evidence index, evidence states and the sex-representation map, with acceptance criteria. Decision records are in [decisions/](decisions/).
- [Track C: a language-model eligibility extractor](ELIGIBILITY_LLM_EXTRACTOR.md) (plan v3, locked 11 November 2026): blind check on the v2 annotation, waiting for the annotation.
- [AI design draft: organ-level lenalidomide model](reviews/2026-11_organ_level_design_draft.md) (12 November 2026): what the body map could truthfully show, with anatomy fixes; steps 1 and 3 approved. Not an independent review.
- [AI evidence search: lenalidomide exposure–efficacy](reviews/2026-11_exposure_efficacy_search.md) (12 November 2026): none found in regulatory reviews or publications; closes nothing, sharpens checklist O7. Not an independent review.
- [AI methods review of Track C (ChatGPT)](reviews/2026-11_chatgpt_track_c_review.md) (12 November 2026): ten findings on the locked language-model extractor test; none invalidates it; a run procedure was added. Not an independent review.
- [AI methods review of acceptance rule v2 (ChatGPT)](reviews/2026-11_chatgpt_f03_review.md) (12 November 2026): eight findings; none invalidates the calculation; the "lower bound" wording is withdrawn. Not an independent review.
- [AI extraction: parameter precision of Gupta 2017, Luo 2021, Li 2017](reviews/2026-11_precision_extraction_gupta_luo_li.md) (12 November 2026): no 95% bootstrap intervals published; what the rule needs before it covers those models.
- [Platform overview](PLATFORM_OVERVIEW.md): the living map of the platform: its structure, what it has, what has been done (the owner's work before AI sessions and since) and what is planned, updated with every batch. Every file is listed in [PLATFORM_FILES.md](PLATFORM_FILES.md), generated from the files.
- [Handoff, 20 November 2026](HANDOFF.md): open work in order, where things are kept, and the rules that are easy to break (the 16 November version is in [history](history/HANDOFF_2026-11-16.md)).
- [Evidence first](EVIDENCE_FIRST_PLAN.md): what the evidence pages need, from a page-by-page read on 18 November 2026, in priority order.
- [Decision 0009, 20 November 2026](decisions/0009-label-content-in-database-with-pinned-manifest.md), accepted, amended 10 December (data on the owner's external drive): label text stored in insert-only database tables, rebuilt from DailyMed files listed in a pinned manifest; raw files stay outside the repository.
- [Full label ingest plan](LABEL_INGEST_PLAN.md): the whole DailyMed prescription release into the label tables on the owner's MarloData drive; steps, the one command the owner runs, and the gates that stop the build.
- [Drug pages plan](DRUG_PAGES_PLAN.md): one page per active moiety from the label release; the ingredient pass that reads kits and moieties, the kit check, page order and trial links. Proposed 10 December 2026.
- [Decision 0010, 23 November 2026](decisions/0010-trial-drug-matching-splits-combination-names.md): trial-to-drug matching will split combination names and match each part exactly, under a locked plan with a sampled review; investigational drugs wait until the first release is done.
- [Decision 0008, 20 November 2026](decisions/0008-patient-profiles-not-patient-records.md): a real patient enters only as a banded profile many people share, computed in the browser and never sent or stored; first form and amendments.
- [Decision 0007, 19 November 2026](decisions/0007-first-release-covers-every-us-labelled-drug.md): the first release covers every drug with a US label, built from the label by script with its review state shown; the owner's choices of 20 November (prescription only; every label, the NDA or BLA holder's first; a pilot on the owner's computer; live trial search outside myeloma).
- [Regroup, 18 November 2026](REGROUP_2026-11-18.md): where the platform stands and the five decisions the owner made that day (evidence first; carfilzomib next; decisions 0005 and 0006).
- [Regroup, 20 November 2026](REGROUP_2026-11-20.md): where the platform stands after batch 24, what was tidied in batch 25, and the proposed order of next steps (the release pipeline first).
- [AI methods review of the blind eligibility results (ChatGPT)](reviews/2026-11_chatgpt_eligibility_results_review.md) (13 November 2026): wording corrected; the shared-error review paused until a reporting plan is fixed; a second annotator recommended next. Not an independent review.
- [AI audit of user-facing wording](reviews/2026-11_overclaiming_audit.md) (10 November 2026): 33 places where wording outran the evidence, and how each was fixed. Not an independent review.
- Conventions for working in the repository: `CLAUDE.md` at the root.

## How far can the results be trusted?

- **What the checks found:** page `/models/findings`. Every locked check in one line, failures included, and whether it was blind (`check_findings.py`, `check_findings_v3.json`).
- [Reviews](reviews/): AI reviews of the platform's work (not independent), with what was done about each finding.
- [Dataset ledger](DATASET_LEDGER.md): which data each model was built from, tuned on or checked against, and the gate that refuses a blind check on seen data.
- [Extraction review](EXTRACTION_REVIEW.md): the owner's review of the 166 extracted values that feed calculations (rounds 1–2, all match), and where the review status is shown.
- [Model scope](MODEL_SCOPE.md): each model's context of use as enforced rules, with evidence tiers.
- [Credibility records](CREDIBILITY_RECORDS.md): one record per model in the ICH M15 structure (`/models/credibility`); model scorecards at `/models`; the first model analysis report (kidney pathway model, `/models/lenalidomide_renal_pathways_2026/report`).
- [Source reconciliation](SOURCE_RECONCILIATION.md): lenalidomide renal sources compared (measured vs Cockcroft–Gault clearance; corrections to two plans).

## Lenalidomide

- [Patient Lab 2.0](PATIENT_LAB_2_0.md): the Hughes and Kim population models, their checks against CC-5013-PK-001 and Bridoux 2016 (2.0g, 2.1c, 2.1e, 2.1h), and the recorded decisions (Cockcroft–Gault weight basis, typical value vs population band).
- [Kidney pathways](SIMULATION_2_RENAL_PATHWAYS.md): filtration, secretion and non-renal clearance (2.0a), end-stage kidney disease (2.0c), the steeper-secretion test that was not adopted (2.0d), the AI review and the bioavailability re-check (2.0e).
- [Dose view](DOSE_OPTIMISATION.md): exposure and relative cytopenia odds at each model's study doses (4.3).
- Guided path: `guided_path.py`, page `/landscape/drugs/lenalidomide/guide` (4.4); seven steps since 5 November, when label pharmacokinetics and interactions were added.
- [Digital human 1.0](DIGITAL_HUMAN_1_LENALIDOMIDE_ELIMINATION.md) and [1.1](DIGITAL_HUMAN_1_1_FLOW_AND_TIME.md): the elimination body map, blood flow, per-pass extraction, the checked time course and its timeline (1.1e).

## Bortezomib

- [Platelet time course and exposure model](SIMULATION_3_BORTEZOMIB_PLATELETS.md): the Lignet 2022 models, the outside checks (Ogawa, CAN-1004, MMY-3021, Reece) and the three failed candidates (Kuan, falling clearance, Iwasaki).
- Research tools (step-numbered documents of October, in [bortezomib/](bortezomib/)): [proteasome target activity](bortezomib/BORTEZOMIB_PROTEASOME_STEP104.md), [peak-evidence review](bortezomib/BORTEZOMIB_EVIDENCE_STEP105.md), [figure review](bortezomib/BORTEZOMIB_FIGURES_STEP106.md), [study-regimen time course](bortezomib/BORTEZOMIB_TIMECOURSE_STEP107.md), [elimination assumptions](bortezomib/BORTEZOMIB_ASSUMPTIONS_STEP108.md), [observation intake](bortezomib/BORTEZOMIB_OBSERVATION_INTAKE_STEPS106_108.md), [discoverable research tools](bortezomib/DRUG_RESEARCH_TOOLS_STEP109.md).

## Other drugs

- [Ixazomib](SIMULATION_3_2_IXAZOMIB.md): Gupta 2017 checked against the dedicated kidney and liver studies (3.2a).
- [Daratumumab](SIMULATION_3_2B_DARATUMUMAB.md): Luo 2021 checked against GEN501 and SIRIUS (3.2b–3.2c).
- [Label-based exposure engine](LABEL_EXPOSURE_ENGINE.md): pomalidomide and dexamethasone (shown), melphalan (not eligible), and the five labels extracted on 4 November 2026 (3.2d: carfilzomib, selinexor, thalidomide, isatuximab, elotuzumab).
- [Special populations](SPECIAL_POPULATIONS.md): kidney, liver, age and body size per drug, every value resolved against its pinned source (4.2).
- [Exposure–effect evidence scan](SIMULATION_4_EVIDENCE_SCAN.md): why no drug yet has a patient-dependent exposure–effect model (4.0).

## Trial design

- [Protocol benchmarking](PROTOCOL_BENCHMARKING.md): eligibility criteria across similar trials; v1 failed its locked check, v2 waits for annotation (4.1).
- Annotation guides: [v3, current](ELIGIBILITY_ANNOTATION_GUIDE_V3.md), [v2](ELIGIBILITY_ANNOTATION_GUIDE_V2.md) (still pins the locked plans) and [v1](ELIGIBILITY_ANNOTATION_GUIDE.md). Why v3: [causes of the v2 corrections](development/ELIGIBILITY_REFERENCE_CAUSES.md).

## Data, schemas and verification foundations

- [Data files](DATA_FILES.md): every pinned JSON file by family, with the latest version and the earlier ones (generated; a test keeps it current).
- [Synthetic patient-state schema v1](PATIENT_STATE_SCHEMA.md).
- [Numerical verification summary](NUMERICAL_VERIFICATION.json) and the [RK4–analytic cross-check (Step 70)](verification/synthetic_numerical_crosscheck_step70.json).
- Check reports: `docs/verification/`. Each one is listed, with its plan and data, in the dataset ledger and on the findings page.
- Early Patient Lab records: [source-equation check (Step 65)](patient_lab/step65/SOURCE_EQUATION_CHECK.md), [data access assessment (Step 66)](patient_lab/step66/DATA_ACCESS_ASSESSMENT.md) and [original-materials checklist](patient_lab/step66/ORIGINAL_MATERIALS_CHECKLIST.md), [verification and validation protocol, draft (Step 67)](patient_lab/step67/VERIFICATION_VALIDATION_PROTOCOL.md).
- Scientific decision records kept as data, in `intelligence_store/data/`:
  - the Kim CL/F equation-form assessment;
  - the Hughes weight-basis assessment;
  - the lenalidomide assay quality review;
  - the dose-proportionality evidence;
  - the reference exposure;
  - the covariate formula registries (v2 current; v1 kept because earlier estimates cite it).

## History

- [history/](history/): earlier roadmaps and checkpoints, and the [Step 26 computational-human proposal](history/FUTURE_PATIENT_LAB_ARCHITECTURE_STEP26.md) (historical; its "Patient Lab 2.0" meant the versioned patient state, not the current plan).
- Installer scripts (`scripts/install_*.py`) from when features arrived as packages were retired on 13 October 2026; they remain in git history.
