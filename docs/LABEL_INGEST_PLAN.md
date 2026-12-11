# Full label ingest: plan

**Status (10 December 2026): done.** The owner ran the ingest on 10 December: 55,195 labels from 55,214 label zips (19 refused as other document types: 18 of type 45129-4, 1 of 53404-0), 2,452,150 sections, 2,947 distinct active ingredients; 6,888 brand, 44,637 generic, 3,670 other; a 1% sample of 541 labels rebuilt identically. The manifest (50.4 MB, sha256 de0bbe3f...) and the database (3.9 GB) are on the MarloData drive; the build report is pinned in the repository (`data/dailymed_rx_release_2026-12-10_build_report_v1.json`).

The first release shows every US prescription label verbatim, one page per active ingredient, with its review state ([decision 0007](decisions/0007-first-release-covers-every-us-labelled-drug.md)). The label pilot passed on 8 December: the reader (method `spl-text-v1`) reproduced 80 of 80 sampled sections ([report](verification/label_pilot_review_v1.json)). This plan takes the same reader to the whole DailyMed human prescription release, with the data on the owner's MarloData drive ([decision 0009](decisions/0009-label-content-in-database-with-pinned-manifest.md), amended 10 December).

This is a build, not a new check: the reader is unchanged and its accuracy was measured by the pilot. The gates below decide whether the build is usable.

## Steps

1. **Download (owner, done 10 December).** From DailyMed's "All drug labels" page, the full release's human prescription parts, into `MarloData/marlo/dailymed/full-rx/`. The browser unzipped each part into a folder of per-label zips; the tooling reads a folder as a part, identified by the SHA-256 of its listing (each member's name and checksum, method `folder-listing-v1`). The six folders, last modified 9 December 2026, hold 55,214 label zips (17.1 GB). A `check` run on 10 December opened all six and read the first 50 of each: 299 human prescription labels and one of another document type (53404-0), which the manifest will refuse with its reason.
2. **Check, manifest, build (owner's Terminal, one command).** From the repository on the iMac:

   ```
   export MARLO_DATA_DIR=/Volumes/MarloData/marlo
   .venv/bin/python scripts/label_ingest_full.py all --release-note "DailyMed full release, human prescription, parts last modified <date shown on the page>"
   ```

   - **check:** each part opens; how many label zips it holds; the first 50 of each read as human prescription labels.
   - **manifest (first pass):** every label read once; the manifest records each part's checksum and, per label, its set ID, version, marketing data, ingredients, the member it came from and its checksums. Labels that cannot be read, are not prescription labels, or repeat a version already listed are recorded as refused, with the reason.
   - **build (second pass):** the tables built from the manifest, each part and label checked against its checksum first.
   - **verify:** a deterministic 1% sample (at least 50 labels) rebuilt into a separate database must give identical rows.

   Expected time: about half an hour (the pilot built 50 labels in half a second). Outputs on the drive: the manifest, the database, a sample-rebuild database and a build report. Nothing is written to the repository and nothing is overwritten.
3. **Record (AI session).** The build report, the manifest's checksum and the parts' checksums are pinned in the repository (`intelligence_store/data/`); the manifest and database stay on the drive.

## Backup

After each ingest or refresh, copy the drive's label data to the backup drive and compare (owner's Terminal):

```
rsync -a --progress /Volumes/MarloData/marlo/dailymed /Volumes/MarloData/marlo/manifests /Volumes/MarloData/marlo/label-db /Volumes/MarloData/marlo/label-pages /Volumes/MarloBackup/marlo/
diff -rq /Volumes/MarloData/marlo/dailymed /Volumes/MarloBackup/marlo/dailymed && diff -rq /Volumes/MarloData/marlo/manifests /Volumes/MarloBackup/marlo/manifests && echo "BACKUP IDENTICAL"
```

First done on 10 December 2026: identical, and the backup manifest's checksum matches the pinned one. The release downloads matter most: DailyMed replaces the full release monthly, so they cannot be downloaded again.

## Gates

- **Stop** if any part cannot be opened, if more than 1% of label zips cannot be read, or if the sample rebuild differs. The command exits with the reason; nothing is recorded until it is investigated.
- **Report, not stop:** labels refused as not prescription labels or as repeated versions; labels with no section text; sections without text (headings whose text is in subsections, as in the pilot); brand, generic and other counts; distinct ingredients.
- **Review state:** every section is shown as "taken from the label by script, not reviewed" (decision 0007). The pilot's result applies to the method, not to any one label.

## Not in this plan

- **Highlights** are not extracted by `spl-text-v1`; a later method version, with its own check.
- **Drug pages** (one per active ingredient, the original NDA or BLA holder's label first), search, change tracking, approval history and exports: each its own plan after the ingest (roadmap, 8 December).
- **Refreshes.** DailyMed publishes daily, weekly and monthly update files. A refresh adds new label versions to the tables (insert-only) under a new manifest; its plan follows the first ingest.
- **Combination-name splitting** for trial-to-drug matching (decision 0010): its own locked plan.

## Risks

- **One backup:** the MarloBackup drive (verified 10 December); refresh it after every ingest (see Backup above).
- **Release structure.** The pilot used per-label zips; the release parts are expected to hold the same zips inside each part. The `check` step confirms this before the long passes, and the code refuses anything else.
- **Scale.** About 55,000 labels have not been read by this reader; structures absent from the pilot may appear. Unreadable labels are counted and, above 1%, stop the build.
