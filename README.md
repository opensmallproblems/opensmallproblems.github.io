# OpenSmallProblems website

The public site at [opensmallproblems.github.io](https://opensmallproblems.github.io/)
is generated from the public [OpenSmallProblems notes](https://github.com/alexlegeartis/OpenSmallProblems).
Edit the research notes there rather than duplicating them here.

The Pages workflow checks out the source repository and builds a static catalog.
It runs on changes to this repository, checks the source hourly, and
can also be run manually from **Actions → Publish OpenSmallProblems → Run workflow**.
No access token or custom domain is needed. The Pages source is **GitHub Actions**.

To build locally, put a checkout of the source notes at `upstream/` and run:

```sh
python -m pip install -r requirements.txt
python build.py --source upstream --output dist
python -m http.server --directory dist 8000
```

The generated pages, sitemap and PDFs are not committed here. The website is
the reading copy; each note links to its source and downloadable proof.

## Lean badges

The upstream `lean-status.json` explicitly lists fully checked notes (`mathlib` or `external`). Partial replays stay unbadged. Each badge links to the corresponding note’s Lean section; the build validates those links.

## Verify a publication

After merging a note in the source repository, check that the live homepage lists
it and that the note page opens its PDF. The homepage’s **Source snapshot** link
identifies the upstream commit that was actually built. If the scheduled run has
not started yet, use the manual workflow rather than treating the Git push as a
completed deployment.
