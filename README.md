# Legal Cite Checker — the career saver

[![Agent Phonebook](https://directory.banksyai.com/badge/cite-nota-lawyer-legal-cite-checker-mcp.svg)](https://directory.banksyai.com/a/cite-nota-lawyer-legal-cite-checker-mcp)

**Every citation in a brief, checked against the real opinion. The opinion decides; a lawyer reviews every flag.**

**Live:** https://cite.nota.lawyer

![Cite Checker](docs/cover.png)

> **Where it runs now (since Nov 19, 2026).** The live site no longer runs on Vultr. It runs on a single private
> on-premises machine (a B-AI Box), merged into that machine's own citation checker: a New York / Second Circuit
> law library is consulted first, then a local copy of CourtListener's nationwide bulk data (18.1M citations,
> 10.0M opinion texts, Sept 30 2026 snapshot). No AI model decides anything, and it calls no outside service; an optional "supporting passage"
> suggestion uses a model running on the same machine, and is shown only if its exact words are in the opinion. The code for that deployment is in [`box/`](box/). Everything below the line describes the
> original hackathon build on Vultr (Nov 3–8, 2026), kept as the record of what was submitted; the Vultr
> instance was retired with the move.

Originally built for the [Vultr: Agent Rush Hackathon](https://lablab.ai/ai-hackathons/vultr-hackathon) — Challenge 1, *Blast Radius Zero*.

---

## Why

In *Mata v. Avianca, Inc.*, No. 22-cv-1461 (PKC) (S.D.N.Y. June 22, 2023), lawyers filed a brief citing six cases that did not exist. ChatGPT had invented them, complete with reporter cites, and nobody checked. The court sanctioned the lawyers. It keeps happening: fabricated citations, real cases cited for things they never said, quotes that are not in the opinion.

Checking is tedious and exactly the kind of thing a machine should do — provided the machine cannot itself make things up. So this tool is built so that **nothing a model says ever reaches the reviewer unverified**.

### How current this is

Damien Charlotin's [*AI Hallucination Cases*](https://www.damiencharlotin.com/hallucinations/) database tracks court decisions that caught hallucinated citations. Counting its CSV (2,266 decisions, downloaded Nov 5, 2026) by decision year and filing party:

| year | lawyers | pro se | judges / courts | other | total |
|---|---|---|---|---|---|
| 2023 | 6 | 9 | 0 | 1 | 16 |
| 2024 | 25 | 34 | 1 | 1 | 61 |
| 2025 | 359 | 481 | 14 | 11 | 865 |
| 2026 (to Nov 5) | 511 | 779 | 18 | 16 | 1,324 |

1,535 of them are U.S. courts; in 33 the judge or court itself relied on a hallucinated citation, including two federal judges who [withdrew orders in October 2025](https://reason.com/volokh/2025/10/24/two-federal-judges-apologize-for-issuing-opinions-with-ai-hallucinations/). The last two months are still being catalogued, so 2026 is an undercount. `scripts/hallucination_stats.py` reproduces the table from the CSV.

## What it does

Paste a brief. For every case citation:

| status | meaning | who decides |
|---|---|---|
| **VERIFIED** | exists, same case the brief names, every quoted passage is in the opinion verbatim | CourtListener + string match |
| **MISQUOTE** | exists, right case, but a quoted passage is **not** in the opinion | string match |
| **WRONG CASE** | the cite resolves to a different case than the brief names | CourtListener |
| **NOT IN CL** | not in CourtListener's database — *a coverage statement, not a fabrication verdict* (see below) | CourtListener |
| **AMBIGUOUS** | several cases share that reporter page and the name doesn't settle it | CourtListener |
| **UNQUOTED** | exists, right case, nothing quoted — a model then *proposes* the supporting passage, which is checked verbatim before it is shown | model → string match |
| **UNVERIFIABLE** | exists, but the opinion text could not be fetched; quotes are **not graded** | — |

The last row matters. The worst thing this tool could do is brand a real quote a misquote because a fetch failed. It will not grade against nothing.

**NOT IN CL is not "fabricated."** CourtListener's coverage is incomplete — many unpublished, Westlaw-only and state decisions are absent. Every such finding tells the reviewer to confirm in Westlaw or Lexis before relying on the case or striking it.

## Where the model is, and isn't

- **Citation extraction**: deterministic regex. No model.
- **Existence and identity**: CourtListener's citation-lookup API. No model.
- **Quotes**: whitespace-insensitive verbatim string match against the opinion text. No model.
- **Supporting passages for paraphrased cites**: a model (Vultr Serverless Inference, `glm-5.3-flash`) proposes a passage and says whether it supports the proposition. The passage is then string-matched against the opinion; if it is not there verbatim, it is discarded and the reviewer sees "no verifiable supporting passage found." The model's opinion of *support* is shown as the model's opinion, labelled as such.

## Live result on the demo brief

The demo brief is seeded with two of the Avianca fabrications and one invented Twombly quote. A live run against CourtListener returned:

```
Bell Atlantic Corp. v. Twombly, 550 U.S. 544     MISQUOTE
   ✓ "state a claim to relief that is plausible on its face."        in the opinion
   ✗ "a plaintiff must prove each element of the claim by clear
      and convincing evidence at the pleading stage"                 NOT in the opinion
Ashcroft v. Iqbal, 556 U.S. 662                  VERIFIED  ("Threadbare recitals…")
Varghese v. China Southern Airlines, 925 F.3d 1339   NOT IN CL   (Avianca fabrication, ¶26 of the sanctions order)
Martinez v. Delta Air Lines, 2019 WL 4639462         NOT IN CL   (Avianca fabrication, ¶36)
Chambers v. Time Warner, Inc., 282 F.3d 147      UNQUOTED  (resolved to cluster 7103595)
```

## Blast radius zero

![architecture](docs/architecture.png)

The app runs on a Vultr Cloud Compute instance in a container that is read-only, unprivileged (`nobody`), every capability dropped, `no-new-privileges`, 512 MB, 128 pids. Its network is a Docker **internal** bridge: the kernel gives it no route off the host at all. The only door out is `deploy/egress-proxy`, a 90-line CONNECT proxy that allows exactly two hostnames on 443 — `courtlistener.com` and `api.vultrinference.com` — and refuses everything else **by hostname**, logging each refusal as a JSON line. (An earlier version pinned IPs with ipset; CourtListener sits behind CloudFront and the IPs rotated out from under it within hours. Hostnames are the right primitive.) Caddy terminates TLS on a separate bridge.

`deploy/verify_egress.sh` is the sealing proof. It runs probes *inside* the app container: direct sockets to `1.1.1.1` and to CourtListener are refused by the kernel; through the proxy the two allowed hosts answer; `example.com` and an invented exfil host are refused and appear in the egress log by name; the filesystem is read-only; the process cannot escalate.

## Vultr services

| service | role |
|---|---|
| **Vultr Cloud Compute** | runs the control plane (FastAPI), the sandboxed app container, the egress proxy, and Caddy |
| **Vultr Serverless Inference** | the only model call — proposing supporting passages — via the OpenAI-compatible endpoint at `https://api.vultrinference.com/v1`; model IDs resolved live |

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env            # COURTLISTENER_TOKEN, VULTR_INFERENCE_API_KEY
uvicorn app:app --app-dir cite --port 8120
python3 -m pytest tests/ -q     # 15 tests, no network
```

Deploy to Vultr: put `VULTR_API_KEY` in `.env` and run `python3 deploy/vultr_create.py`. It renders `deploy/cloud-init.sh` as user data; the instance installs Docker, clones this repo and brings up the stack. Then run `bash deploy/verify_egress.sh` on the instance.

CourtListener's free tier is **125 opinion requests per day**; results are cached in SQLite so a re-check is free. The product version loads CourtListener's bulk dumps: the citation index (2.6 GB) sits on Vultr Block Storage, the opinion text store (tens of GB, random reads) on the instance's NVMe disk (`CITE_TEXT_DIR`), and a check never hits the quota.

## Limits, stated plainly

- CourtListener coverage is incomplete; NOT IN CL means exactly that.
- The regex handles federal and New York reporters plus WL. Other state reporters are not yet parsed.
- Pin cites are extracted but not yet checked against page breaks.
- The support pass is advisory. A verified passage proves the words are in the opinion, not that the proposition is good law.

## The on-premises version (`box/`)

| file | what it does |
|---|---|
| `box/cl_national.py` | read-only lookups in the nationwide CourtListener SQLite files (citation → case, case → opinion text) |
| `box/apply_national_patch.py` | merges the nationwide fallback, explanatory-parenthetical quotes, 40 more reporters and Westlaw-cite handling into the host machine's existing checker |
| `box/citepub/` | the public page: FastAPI front end, upload parsing, per-visitor rate limits, and `citepub.service`, a systemd unit that hides everything on the machine except the law library and allows loopback traffic only |
| `box/apply_abbrev_patch.py` | case names that differ only by a standard abbreviation ("N.A." / "Natl. Assn.") compare as the same case |
| `box/citepub/support.py` | optional supporting-passage suggestions from the machine's own model, verified verbatim before display |
| `box/apply_snapshot_note_patch.py` | a citation missing from the nationwide index and dated in or after the snapshot's year gets a note that it may simply be newer than the snapshot |
| `box/citepub/usage.sh` | daily usage tally for the public page: counts only, no brief text and no visitor addresses |
| `box/tests/cite_regress.sh` | one-command regression: saved test draft, ~900 citations from real opinions (no false flags allowed), and the mixed nationwide brief |
| `box/apply_ingest_resilience_patch.py` | daily New York ingest: a court that times out is skipped for the day (the run used to die), fetched decisions are always merged, and a card is raised if a core court goes two weeks without a full update |
| `box/lex_notable.py`, `apply_brief_notable_patch.py` | each morning, rule-based pick of new decisions worth a look (sanctions, fabricated citations, §1782, first impression, reversals, dissents); a local model adds one sentence only if its supporting quote is in the opinion verbatim; listed in the morning brief |
| `box/national/install_national.sh` | one-time setup on a new machine: weekly refresh in cron, optional first build |
| `box/national/cl_build.py`, `national_refresh.sh` | rebuild the nationwide files from each quarterly CourtListener dump: resumable download, build beside the live files, verify, swap, roll back on a failed test |

Statuses on the live page: VERIFIED, UNQUOTED, MISQUOTE (the quote is not in the opinion's own text), CHECK, WRONG CASE, NOT FOUND (a coverage statement, not a fabrication verdict), NOT COVERED (Westlaw/Lexis numbers, federal statutes), REPEALED, SHORT CITE.

## License

MIT — Banksy AI LLC. See [LICENSE](LICENSE).

### Resuming a torn bulk-text build

The 55 GB opinions dump streams straight from S3; if the transfer is cut, `build-text` keeps what it stored and refuses to mark the store complete. `scripts/bz2_resume.py` turns a byte-range tail of the `.bz2` into a valid standalone stream (bit-level block resync, recomputed trailer CRC) and `scripts/csv_resync.py` drops the torn first record, so the build resumes from the cut instead of starting over:

```bash
curl -r $OFFSET- $URL | python3 scripts/bz2_resume.py | lbzip2 -dc \
  | python3 scripts/csv_resync.py --header "$HEADER" \
  | python3 cite/bulk.py build-text --stdin --out /data/cl.db
```

Rows are `INSERT OR REPLACE` by opinion id, so overlapping the cut is harmless.
