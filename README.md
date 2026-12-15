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

## Note PDF format

For new and revised original notes, use the [standard LaTeX article layout](https://github.com/alexlegeartis/OpenSmallProblems/blob/583f41def24ab36366ab909a6b192a55170a6741/results/number-theory/erdos-mahler-effective-s-parts/note.tex). Keep the normal title, with the original problem year where known, and a short abstract. State and prove the main result before extensions. Put **AI Usage** in its own section before the references.

Compile and inspect the PDF before committing it with the matching source. Pages copies the committed PDF as-is; it does not compile LaTeX. After a revision, check that the public link serves the updated file.

## Lean badges

The upstream `lean-status.json` explicitly lists fully checked notes (`mathlib` or `external`). Partial replays stay unbadged. If a revision strengthens the main theorem, a replay of the earlier version stays linked in the proof notes, but it does not earn a full-proof badge for the revision. Each badge links to the corresponding note’s Lean section; the build validates those links. A replay may fully verify a named family within a note without covering its other theorems. The [Borsuk note](https://opensmallproblems.github.io/notes/borsuk-upper-bounds/#lean-formalization), for example, has a Mathlib-only badge after the Jung–Lassak placement was proved in the same replay.

The [Green Problem 25 note](https://opensmallproblems.github.io/notes/green25-monochromatic-sums/#lean-formalization) has a Mathlib-only replay of every claimed tradeoff, including the asymptotic color count. The badge certifies the theorem in the note, not a matching lower bound for the open problem.

“Mathlib + external” marks a complete proof from the mathematical inputs named on the note page. It does not change whether the result is conditional: for example, the updated [smooth-run and binomial bounds](https://opensmallproblems.github.io/notes/abc-cramer-erdos-smooth-runs/#lean-formalization) still depend on the stated prime-gap hypothesis.

The [Marcus rank-two note](https://opensmallproblems.github.io/notes/marcus-block-permanent-rank-two/#lean-formalization) has a complete Lean replay from the small-block cases of Tubbenhauer’s Theorem 1A.1. The proof checks the reduction of a complex positive semidefinite matrix of rank at most two to its Gram representation.

The [Erdős–Szemerédi note](https://opensmallproblems.github.io/notes/erdos-szemeredi-balanced-sieve-equality/#lean-formalization) verifies both prime partitions, including a single fixed partition along an increasing sequence, from the prime number theorem and Mertens's estimates.

## Homepage catalogue

The default is global publication chronology, with a significance sort and single-area tag filters.
Search, order and area can be shared with the catalogue URL. Equal significance falls back to date;
entries without ratings sort below rated entries. The no-JavaScript reading order remains chronological.

The 1–5 significance ratings in `catalogue.json` are subjective editorial assessments, separate from
scope, proof type, and Lean badges. Reserve three stars for a major advance or a substantial question settled. Four marks a standout advance. Five requires an answer to the exact question documented in the `wikipedia_questions` link map. Restricted cases, related problems, and reductions to open hypotheses do not qualify. `question_years` supplies the historical date or identifies a newer formulation; posting dates are unchanged. The externally hosted Rudin preprint links to the canonical
arXiv record and PDF; its listing date is the arXiv submission timestamp.

For a reduction between decision problems, name the oracle’s input class and the problem the reduction solves. A proof of the reduction does not itself show that either decision problem is decidable.

## Verify a publication

After merging a note in the source repository, check that the live homepage lists
it and that the note page opens its PDF. The homepage’s **Source snapshot** link
identifies the upstream commit that was actually built. If the scheduled run has
not started yet, use the manual workflow rather than treating the Git push as a
completed deployment.

The [planar converse-plank note](https://opensmallproblems.github.io/notes/planar-converse-plank-bound/#lean-formalization) has a Mathlib-only proof of the finite covering theorem at the exact threshold, including equality, with the original widths and orientations.

The [Füredi disk-covering note](https://opensmallproblems.github.io/notes/furedi-disk-covering/#lean-formalization) checks the finite and countable forms at the closed 49/20 threshold in Lean, from the published rectangle and two-cap results and an exact integer certificate.

The [spherical latitude note for Erdős #660](https://opensmallproblems.github.io/notes/erdos-660-spherical-latitudes/#lean-formalization) checks both distance bounds, the arithmetic count and the equal-order consequence in Lean, with the published Beukers–Smyth and Mann results as explicit inputs.

The [convex Heilbronn note](https://opensmallproblems.github.io/notes/convex-heilbronn-square-rounding-deficit/#lean-formalization) has a complete Lean proof of both rounding-gap inequalities. Trela’s published ear and direction/perimeter inputs are stated explicitly in the replay.

The [rich-circle transfer for Erdős #827](https://opensmallproblems.github.io/notes/erdos-827-rich-circle-transfer/#lean-formalization) is checked in Lean, including the implication from #104 and the multiplicity consequence, with the published uncrowded hypergraph bound as an explicit input.

The [hereditary block comparison](https://opensmallproblems.github.io/notes/complete-intersection-block-stars/) now covers every pairwise-intersecting trace pattern on at most six core vertices, as well as canonical blocks and Hilton–Milner-type families. The unrestricted conjectures remain open. The note includes exact certificates and an independent checker for all six-core patterns.

[Erdős #976](https://opensmallproblems.github.io/notes/erdos-976-polynomial-prime-spectrum/#lean-formalization) is verified in Lean for both asymptotics, with single-polynomial Bateman–Horn as an explicit hypothesis and a reproducible Lean source package.

The [Erdős preimage-density note](https://opensmallproblems.github.io/notes/erdos-preimage-densities/) now uses the collection's article format, with a self-contained abstract and a precise theorem statement. The proof and Lean result are unchanged.
