# Drug pages from the label release: plan

**Status (10 December 2026): proposed, for the owner's approval.** Nothing in this plan has been built.

The first release shows every US prescription label verbatim, one page per active ingredient, the original NDA or BLA holder's label first, with its review state ([decision 0007](decisions/0007-first-release-covers-every-us-labelled-drug.md)). The labels are in the database on the MarloData drive: 55,195 labels from the release of 9 December 2026, read by method `spl-text-v1`, which passed the label pilot ([ingest plan](LABEL_INGEST_PLAN.md)). This plan turns that database into pages.

## What the database shows (read-only queries, 10 December 2026)

- **Labels and versions.** 55,195 labels under 52,886 set IDs: 2,297 set IDs appear in two versions and 6 in three. A page shows the newest version of each set ID; the older versions are listed under it as earlier versions in the same release.
- **Ingredient sets.** Labels with recorded ingredients form 3,514 distinct ingredient sets: 1,945 single ingredients and 1,569 combinations. 241 labels have more than ten active ingredients (mostly allergenic extracts and multi-ingredient unapproved products).
- **Brand labels.** 2,159 sets have at least one NDA or BLA label; 1,137 of them have more than one (repackagers and relabellers carry the holder's application number). 1,355 sets have none.
- **Labels with no ingredient recorded: 1,353 set IDs**, including 266 NDA or BLA labels (for example IMDELLTRA, SEROSTIM, WINREVAIR, XIAFLEX, LUPRON DEPOT). In a sample of 30 of them, 24 are kits: the active ingredients sit in the kit's parts (`partProduct`), which `spl-text-v1` does not read. The other 6 list no active ingredient at all.
- **Salt forms are separate.** `spl-text-v1` records the ingredient substance (for example METFORMIN HYDROCHLORIDE), not the active moiety (metformin). The labels also record the active moiety, which the reader does not yet keep.

The section text, the counts and the pilot result are unaffected by the two gaps above. Both affect only which page a label is listed on.

## Decisions for the owner (recommended option first)

1. **Page unit: active moiety (recommended) or ingredient substance as now.** By moiety, a drug's salt forms and esters share one page (metoprolol tartrate and metoprolol succinate on the metoprolol page, shown as separate groups); by substance, each salt has its own page. Moiety matches how trials name drugs, so it also helps trial links (decision 0010). It needs the ingredient pass below.
2. **Brand label first: by application number, holder named later (recommended), or guess the holder now.** The release does not say which labeller holds an application; repackagers carry the same NDA or BLA number. The page groups NDA and BLA labels by application number, newest first, and says the holder is not yet identified. The holder is named when the approval history (Drugs@FDA, roadmap item 5 of 8 December) is added. Guessing from labeller names is not offered.

## Build

1. **Ingredient pass, method `spl-ingredients-v2` (iMac, about 30 minutes).** It re-reads every label in the pinned manifest, checksums first, and records for each label: active ingredients from products and kit parts, each ingredient's active moiety (UNII and name), and the labeller's name. Rows go to a new database on the drive, `MarloData/marlo/label-pages/pages_de0bbe3fb8a9_v1.sqlite`, insert-only like the label tables. The 3.9 GB label database is not changed, so its backup stays valid.
2. **Page index (same run).** From the ingredient pass: one page per moiety set (a single moiety or a fixed combination); each label listed on exactly one page; single-moiety pages list the combination pages that contain them. Order on a page: NDA and BLA labels grouped by application number; then authorised generics; then ANDA labels; then others (unapproved, medical gases, export only, and so on); newest effective date first within each group. A content digest over the index tables is recorded, as for the label tables.
3. **Gates (automatic, stop if failed).**
   - Every label that is not a kit gives the same ingredient substances under v2 as under `spl-text-v1`.
   - Every label with at least one active ingredient is on exactly one page.
   - A 1% rebuild gives identical rows.
4. **Reported, not stopping.** Labels still without an active ingredient (listed on an "unassigned labels" page with the reason); pages by size; kits read; moieties that merge more than one substance.

## Check: kit ingredients (locked plan, owner review)

The ingredient lists of kits are new reader output, and they decide which page a kit appears on. Before the pages are shown, a locked plan draws 20 kit labels at random. The owner compares each kit's active ingredients and moieties with its DailyMed page. Pass: 20 of 20 correct, a one-sided 95% lower bound of 0.86. Otherwise the reader is fixed and a new sample is drawn. The plan is registered in the dataset ledger and the findings file before the draw, as the label pilot was. Non-kit labels are covered by the equality gate above, not by review.

## Pages

- **Index:** `/landscape/labels/`, A to Z by moiety name with a name filter. Full-text search across labels is its own plan (roadmap item 3).
- **Drug page:** `/landscape/labels/<moiety-slug>`. Moiety names and UNII; the label list in the order above, with labeller, marketing category, application number, effective date and a link to the label on DailyMed; combination pages containing the moiety.
- **Label view:** the label's sections verbatim with their headings, as read by `spl-text-v1`. Highlights are not shown (not read by this method). Every section carries "Taken from the label by script, not reviewed" and a link to the pilot result. `evidence_states.py` gains this state (`script_extracted`), below every reviewed state.
- **Trials:**
  - Every page links to a live ClinicalTrials.gov search for the moiety name, labelled unfrozen, unclassified and liable to change (decision 0007, choice 5).
  - Frozen myeloma cohort links appear only through reviewed mappings. For the ten catalogue drugs, a pinned file maps each catalogue entry to its moiety UNII, checked by the owner on DailyMed. The other 579 cohort drug names come through the decision 0010 matching plan, whose scope this plan extends to matching on label moiety names.
- **Without the drive:** the pages say the label data drive is not connected; nothing is cached in the repository.

## The ten catalogue drugs

Once the kit check passes, their AI-written safety and interaction summaries are no longer shown. In their place, the drug page links to its label page, with the boxed warning, warnings and precautions, and drug interaction sections of the NDA or BLA label (decision 0007, amendment of 23 November). Values that feed calculations and checks do not change. A regression test pins the current catalogue page output and every model input before this step.

## Order of work

1. Regression tests: current catalogue drug page output and the model inputs that read catalogue values.
2. `spl-ingredients-v2` reader and page index builder, tested on the pilot fixtures in the repository.
3. Owner runs the ingredient pass and page build on the iMac; the build report is pinned in the repository.
4. Kit check: plan locked and committed, draw, owner review, result committed (two commits).
5. Pages, the review state, and the catalogue summaries replaced.

## Not in this plan

Search, change tracking, approval history and exports (roadmap, 8 December); refreshes from DailyMed updates; Highlights; over-the-counter labels; investigational drugs (decision 0010, deferred).

## Risks

- **Moiety merges hide real product differences** (for example extended-release and immediate-release salts). Mitigation: substances and dosage forms stay as visible groups on the page; nothing is merged in the label text.
- **Large pages** (oxygen has 1,244 labels, hydrochlorothiazide 829). Mitigation: the label list is paged; the brand group is always shown first.
