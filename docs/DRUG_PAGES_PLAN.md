# Drug pages from the label release: plan

**Status (11 December 2026): approved by the owner ("i approve", 11 December), with both recommended options: one page per active moiety, salt forms grouped on it, and brand labels grouped by application number with the holder named later. Steps 1 to 3 are done (below); the kit check passed on 11 December (step 4); the pages are in the app (step 5, 11 December); on 14 December the page unit changed to the active ingredient as coded (index v2, below); on 15 December the ten catalogue drugs' pages switched to their labels' own text. The plan is complete.**

The first release shows every US prescription label verbatim, one page per active ingredient, the original NDA or BLA holder's label first, with its review state ([decision 0007](decisions/0007-first-release-covers-every-us-labelled-drug.md)). The labels are in the database on the MarloData drive: 55,195 labels from the release of 9 December 2026, read by method `spl-text-v1`, which passed the label pilot ([ingest plan](LABEL_INGEST_PLAN.md)). This plan turns that database into pages.

## What the database shows (read-only queries, 10 December 2026)

- **Labels and versions.** 55,195 labels under 52,886 set IDs: 2,297 set IDs appear in two versions and 6 in three. A page shows the newest version of each set ID; the older versions are listed under it as earlier versions in the same release.
- **Ingredient sets.** Labels with recorded ingredients form 3,514 distinct ingredient sets: 1,945 single ingredients and 1,569 combinations. 241 labels have more than ten active ingredients (mostly allergenic extracts and multi-ingredient unapproved products).
- **Brand labels.** 2,159 sets have at least one NDA or BLA label; 1,137 of them have more than one (repackagers and relabellers carry the holder's application number). 1,355 sets have none.
- **Labels with no ingredient recorded: 1,353 set IDs**, including 266 NDA or BLA labels (for example IMDELLTRA, SEROSTIM, WINREVAIR, XIAFLEX, LUPRON DEPOT). In a sample of 30 of them, 24 are kits: the active ingredients sit in the kit's parts (`partProduct`), which `spl-text-v1` does not read. The other 6 list no active ingredient at all.
- **Salt forms are separate.** `spl-text-v1` records the ingredient substance (for example METFORMIN HYDROCHLORIDE), not the active moiety (metformin). The labels also record the active moiety, which the reader does not yet keep.

The section text, the counts and the pilot result are unaffected by the two gaps above. Both affect only which page a label is listed on.

## Change of page unit (14 December): one page per active ingredient as coded

Linking the ten catalogue drugs showed that labels state the active moiety inconsistently. 141 ingredient substances (about 9,400 ingredient rows) are given more than one moiety by different labels. Examples:

- **Cyclophosphamide:** 35 labels state 4-hydroxycyclophosphamide, a metabolite; 2 state cyclophosphamide anhydrous; 1 states cyclophosphamide. The drug was split over three pages.
- **Amoxicillin:** 598 labels state amoxicillin anhydrous and 23 state amoxicillin. Lisinopril is split the same way (349 and 29).
- **Metabolites as moieties:** benazepril labels mostly state benazeprilat, valacyclovir labels acyclovir, fenofibrate labels fenofibric acid.
- **Inorganic salts** are stated as two ions, so potassium chloride was on a page "CHLORIDE ION and POTASSIUM CATION".

The kit check did not catch this: the reader reports what each label states, correctly. Three options were put to the owner: one page per active ingredient as coded, with links between forms that share a stated moiety; one page per moiety taken from FDA's substance registry instead of the labels (a new outside source, not yet confirmed to contain the relationship); or the v1 pages with a note. The owner chose the first ("I prefer option 1", 14 December).

**Index v2 (`drug-page-index-v2`):** one page per active ingredient UNII, or per set of them (fixed combinations); title from the label's ingredient name. Salts and forms have their own pages: metoprolol tartrate and metoprolol succinate are separate. Each page lists the moieties its labels state and links the other single-ingredient pages whose labels state the same moiety. Kits are placed and cross-listed by the same rule. The ingredient rows are copied unchanged from the v1 database, and the copy is checked identical, so no label is read again. The kit check's findings on reading kit ingredients still apply; page placement follows the same rule, keyed on the ingredient instead of the moiety. The text below describes v1 where it says moiety.

**Built 14 December** in the Claude workspace on the owner's iMac (`scripts/label_pages_build_v2.py`, seconds): ingredient rows of all 55,195 labels copied identical; **3,093 pages (2,093 single ingredients, 1,000 combinations)**; 52,589 labels placed, 297 unassigned as before; 671 kits on combination pages, listed 1,198 times on single-ingredient pages; 2,093 pages with an NDA or BLA label. Report pinned (`data/drug_pages_build_report_2026-12-14_v2.json`); the v1 report stays pinned as the source of the copied rows. The ten catalogue drugs map to 12 pages: cyclophosphamide (36 labels) and cyclophosphamide anhydrous (2); dexamethasone (125) and dexamethasone sodium phosphate (84); one page each for the others.

## Decisions (the owner chose the recommended option for both, 11 December)

1. **Page unit: active moiety (recommended) or ingredient substance as now.** By moiety, a drug's salt forms and esters share one page (metoprolol tartrate and metoprolol succinate on the metoprolol page, shown as separate groups); by substance, each salt has its own page. Moiety matches how trials name drugs, so it also helps trial links (decision 0010). It needs the ingredient pass below.
2. **Brand label first: by application number, holder named later (recommended), or guess the holder now.** The release does not say which labeller holds an application; repackagers carry the same NDA or BLA number. The page groups NDA and BLA labels by application number, newest first, and says the holder is not yet identified. The holder is named when the approval history (Drugs@FDA, roadmap item 5 of 8 December) is added. Guessing from labeller names is not offered.

## Build

1. **Ingredient pass, method `spl-ingredients-v2` (iMac, about 45 minutes: the release is read three times, for the checksums, the pass and the 1% sample).** It re-reads every label in the pinned manifest, checksums first, and records for each label: active ingredients from products and kit parts, each ingredient's active moiety (UNII and name), and the labeller's name. Rows go to a new database on the drive, `MarloData/marlo/label-pages/pages_de0bbe3fb8a9_v1.sqlite`, insert-only like the label tables. The 3.9 GB label database is not changed, so its backup stays valid.
2. **Page index (same run).** From the ingredient pass: one page per moiety set (a single moiety or a fixed combination); each label listed on exactly one page; single-moiety pages list the combination pages that contain them. Order on a page: NDA and BLA labels grouped by application number; then authorised generics; then ANDA labels; then others (unapproved, medical gases, export only, and so on); newest effective date first within each group. A content digest over the index tables is recorded, as for the label tables.
3. **Gates (automatic, stop if failed).**
   - Every label that is not a kit gives the same ingredient substances under v2 as under `spl-text-v1`.
   - Every label with at least one active ingredient is on exactly one page.
   - A 1% rebuild gives identical rows.
4. **Reported, not stopping.** Labels still without an active ingredient (listed on an "unassigned labels" page with the reason); pages by size; kits read; moieties that merge more than one substance.

## Dry run on real labels (11 December, before the build)

The `spl-ingredients-v2` reader was run, outside the build, on all 1,353 labels with no ingredient under `spl-text-v1` and on 1,500 other labels drawn at random (seed 7):

- **Equality:** all 1,500 labels that are not kits gave exactly the substances `spl-text-v1` gave; no kit lost one.
- **Kits:** 1,056 of the 1,353 are kits whose ingredients the new reader finds; 297 still have no active ingredient coded by UNII and will be listed as unassigned.
- **Accessories coded as active.** Some kits code accessories as active ingredients: the LUPRON DEPOT kit lists isopropyl alcohol (its prep pad) beside leuprolide acetate. Deciding which parts are accessories would be a judgement the label does not state. So each kit is placed on the page of all its moieties, as the label states them, and is also listed on the single-moiety page of each (for LUPRON DEPOT, the leuprolide page). The kit check below covers both.
- Every label read states an active moiety for every active ingredient; 4 of the 1,353 have no labeller name.

## Check: kit ingredients (locked plan, owner review)

The ingredient lists of kits are new reader output, and they decide which page a kit appears on. Before the pages are shown, a locked plan draws 20 kit labels at random. The owner compares each kit's active ingredients and moieties with its DailyMed page, and checks that the kit is listed on the page of each of its moieties. Pass: 20 of 20 correct (Clopper–Pearson two-sided 95% lower bound 0.832, the convention of the label pilot). Otherwise the reader is fixed and a new sample is drawn. The plan is registered in the dataset ledger and the findings file before the draw, as the label pilot was. Non-kit labels are covered by the equality gate above, not by review.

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

1. **Done (11 December):** regression test of the ten catalogue drugs' data (`tests/test_catalogue_regression_before_drug_pages.py`). It pins each entry's aliases, source, mechanism, safety and interaction references and the drug knowledge report built from them. Values that feed calculations come from their own pinned files, which this plan does not touch.
2. **Done (11 December):** `spl-ingredients-v2` reader and page index builder (`intelligence_store/label_pages.py`, `scripts/label_pages_build.py`, `tests/test_label_pages.py`, on made-up labels).
3. Owner runs the ingredient pass and page build on the iMac:

   ```
   export MARLO_DATA_DIR=/Volumes/MarloData/marlo
   mkdir -p "$MARLO_DATA_DIR/label-pages"
   .venv/bin/python scripts/label_pages_build.py
   ```

   **Done (11 December):** both gates passed (no label differs from `spl-text-v1`; the 1% sample of 541 labels rebuilt identically). 55,195 labels read; 1,223 kits with ingredients in their parts; 2,686 distinct moieties from 3,044 substances (323 moieties have more than one salt form or substance). **2,819 pages: 1,862 single moieties, 957 combinations.** 52,589 set IDs placed (newest version each), 297 unassigned (no active ingredient coded); 672 kits on combination pages, listed 1,313 times on single-moiety pages. 1,963 pages have an NDA or BLA label; 514 have more than one brand application. Largest pages: oxygen (1,013 labels), gabapentin, metoprolol, diclofenac, metformin. The pages database (38 MB) is on the drive; the report is pinned (`data/drug_pages_build_report_2026-12-11_v1.json`, `label_pages.load_build_report`). Add `label-pages` to the backup copy.
4. Kit check: **plan locked 11 December** (`data/label_kit_ingredients_check_plan_v1.json`, `intelligence_store/kit_check.py`: seed 20261211, 30 kits drawn, first 20 reviewable counted, pass only if all 20 match); **drawn 11 December** after the plan commit, from 1,168 placed kits (`data/label_kit_check_review_sheet_v1.json`; review page `scripts/kit_check_review_page.py`); **passed 11 December:** the owner found all 30 kits matching DailyMed, 20 of 20 counted (95% lower bound 0.832; [report](verification/label_kit_check_review_v1.json); finding `label_kit_ingredients_v2`; ledger v24, not blind).
5. Pages, the review state, and the catalogue summaries replaced. **Pages done (11 December):** `/landscape/labels/` (A to Z and name search), `/landscape/labels/<drug>` (labels grouped and paged by 100, forms on the page, kits and combinations, live trial search), `/landscape/labels/label/<set ID>` (every section verbatim, with the review state and the two checks), `/landscape/labels/unassigned`; `intelligence_store/label_pages_view.py` (read-only; refuses a pages database whose index digest differs from the pinned one) and `landscape_ui/label_page_routes.py`. Lists show each label's product name as its own title gives it ("...needed to use REVLIMID safely..."). Without the drive the pages answer 503 and say why. Checked on the real data in the iMac workspace (REVLIMID first on the lenalidomide page; its boxed warning and sections 1 to 17 shown). **Catalogue drugs done (15 December):** the ten catalogue drugs' pages link to their 12 label pages (`data/catalogue_label_pages_v1.json`; codes taken from the label data and checked by the owner on FDA's UNII search, "codes are ok", 15 December) and show, in place of the AI-written safety and interaction summaries, the boxed warning, warnings and precautions, and drug interactions sections of the label the catalogue already cites, verbatim, with the review state. The catalogue cites HEMADY under a set ID no longer in the release; the file records its set ID in the release (6b9cf32c…, NDA211379, as on the owner's own copy). Without the drive the page says the label data are not available. The catalogue data and the interaction references that feed other pages are unchanged (pinned by `tests/test_catalogue_regression_before_drug_pages.py`).

## Not in this plan

Search, change tracking, approval history and exports (roadmap, 8 December); refreshes from DailyMed updates; Highlights; over-the-counter labels; investigational drugs (decision 0010, deferred).

## Risks

- **Moiety merges hide real product differences** (for example extended-release and immediate-release salts). Mitigation: substances and dosage forms stay as visible groups on the page; nothing is merged in the label text.
- **Large pages** (oxygen has 1,244 labels, hydrochlorothiazide 829). Mitigation: the label list is paged; the brand group is always shown first.
