# Ad Performance Aggregator (FV-SEC001 solution)

A Python 3.12 console tool that streams a ~1 GB ad performance CSV once, aggregates it per `campaign_id`, and writes the top 10 campaigns by CTR and the top 10 by lowest CPA. It uses only the standard library and runs entirely in Docker, so nothing is installed on the host and the dataset never touches the host disk.

The original challenge text is kept unchanged [below](#original-challenge-text). The table maps each requirement to where it is met.

| Challenge requirement | Where |
|---|---|
| Setup instructions, how to run | [Setup](#setup), [Run](#run) |
| Libraries used | [Libraries](#libraries) |
| Processing time for the 1 GB file, peak memory | [Performance](#performance-1-gb-file) |
| `top10_ctr.csv`, `top10_cpa.csv` | [`results/top10_ctr.csv`](results/top10_ctr.csv), [`results/top10_cpa.csv`](results/top10_cpa.csv) |
| Error handling (missing file, malformed rows, edge cases) | [Error handling](#error-handling) |
| Tests | [Tests](#tests) |
| Documented decisions | [Decisions](#decisions) |
| Dockerfile, benchmark log | [`Dockerfile`](Dockerfile), [`benchmark.log`](benchmark.log) |
| `PROMPTS.md` | [`PROMPTS.md`](PROMPTS.md) |

## Setup

Requirement: Docker. Commands are for a POSIX shell run from this folder. On Windows Git Bash prefix `MSYS_NO_PATHCONV=1` to the `docker` commands and replace `$(pwd)` with `$(pwd -W)`.

1. Build the image (Python 3.12 slim, no dependencies to install):

   ```bash
   docker build -t adagg .
   ```

2. Extract the dataset into a Docker named volume. The zip is mounted read-only and unpacked inside a container, so the 1 GB CSV is never written to the host:

   ```bash
   docker volume create adagg-data
   docker run --rm -v adagg-data:/data \
     -v "$(pwd)/ad_data.csv.zip:/src/ad_data.csv.zip:ro" \
     python:3.12-slim python -m zipfile -e /src/ad_data.csv.zip /data
   ```

   This produces `/data/ad_data.csv` (1,043,304,870 bytes, 26,843,544 rows) in the volume. Remove it later with `docker volume rm adagg-data`.

The repository also has a dev container (`.devcontainer/devcontainer.json`) that builds the same image and mounts `adagg-data` at `/data`.

## Run

```bash
docker run --rm -v adagg-data:/data:ro -v "$(pwd)/results:/app/results" \
  adagg python aggregator.py --input /data/ad_data.csv --output results/
```

`--input` is the CSV and `--output` is a directory (created if missing). The tool writes `top10_ctr.csv` and `top10_cpa.csv` there, prints `skipped N malformed rows` to stderr, and exits 0. On the full file this takes about 90 seconds.

Output format matches the challenge: header `campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA`, `total_spend` and `CPA` with 2 decimals, `CTR` with 4, `\n` line endings, no quoting. A campaign with zero conversions has an empty CPA cell in `top10_ctr.csv` and is left out of `top10_cpa.csv`.

## Tests

```bash
docker run --rm adagg
```

The image's default command is `python -m unittest` (32 tests, under a second). They cover the CLI as a subprocess on fixtures generated in temp directories (the challenge's 4-row example, malformed rows, missing file, bad header, empty and header-only files, output directory creation, exact formats) plus unit tests for spend-to-cents, half-up rounding, exact-ratio ranking, zero-conversion handling and fewer-than-10 or zero campaigns. The 1 GB run is a manual benchmark, not part of the suite.

## Libraries

Python 3.12 standard library only (`csv`, `re`, `datetime`, `fractions`, `argparse`, `pathlib`, `unittest`; `resource` only for the memory measurement). Docker base image: `python:3.12-slim`. No third-party packages.

## Performance (1 GB file)

Measured once on the full dataset, in Docker Desktop (WSL2) on a Windows host, with the dataset in a named volume. Full details in [`benchmark.log`](benchmark.log).

| Measurement | Result |
|---|---|
| Processing time | 92 s (92.08 s wall; 1:32.14 with `/usr/bin/time -v`) |
| Peak memory (`ru_maxrss`) | 19,016 KiB, about 18.6 MiB |
| Malformed rows | 0 |

The design notes for this tool (ticket 03) targeted about 60 s and about 14 MB, based on an earlier measurement of 47.9 s and 13.9 MB. Those targets were not met in the measured Docker Desktop on Windows run above (92 s, about 18.6 MiB); the cause was not investigated, so no explanation is claimed.

Timing depends on the host, and Docker on a Windows host is slower than native Linux. A re-run while writing this README gave about 90 s and 19,268 KiB.

Peak memory method: `ru_maxrss` read in-process via `resource.getrusage(resource.RUSAGE_SELF)` (KiB on Linux) through a `python -c` wrapper around `main()`:

```bash
docker run --rm -v adagg-data:/data:ro adagg python -c "import resource, sys, time; from ad_aggregator.cli import main; t = time.perf_counter(); code = main(['--input', '/data/ad_data.csv', '--output', '/tmp/out']); print(f'wall {time.perf_counter() - t:.2f} s, ru_maxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB'); sys.exit(code)"
```

It was cross-checked once with GNU `/usr/bin/time -v` in a throwaway container (`apt-get install time`, not part of the image), which reported 19,068 KiB, within 52 KiB of `ru_maxrss` since both read the same kernel counter. cgroup peak and `docker stats` were rejected as less direct. Memory stays near 19 MiB because the file is streamed row by row and only 50 campaign totals are kept.

## Correctness check

The committed top 10 lists were cross-checked once against an independent computation: a separate throwaway script (not committed) read the same file in another container (`tail | cut`, one-pass aggregation, `Decimal` for spend, exact rational ordering for CTR, ties by `campaign_id`) and wrote its own two files. Both are byte-identical to `results/top10_ctr.csv` and `results/top10_cpa.csv` (see `benchmark.log`).

## Error handling

- Missing or unreadable input file: `error: ...` on stderr, exit 1.
- Wrong or missing header (must be exactly `campaign_id,date,impressions,clicks,spend,conversions`): error, exit 1.
- Malformed data rows are skipped, each reported on stderr as `warning: line N: reason`, followed by a skipped count; the run still exits 0. A row is malformed when it has the wrong column count, an empty `campaign_id`, an invalid `YYYY-MM-DD` date, a non-integer or negative `impressions`, `clicks` or `conversions`, a `spend` that is not a plain non-negative decimal with at most 2 decimal places (`12`, `1394.6`, `64.29`; negative, exponent forms such as `1e3`, or 3+ decimals are rejected), or `clicks > impressions`.
- Input that is not valid UTF-8 (a leading BOM is accepted) or that the CSV parser cannot read (for example a field over 131,072 characters) stops the run with `error: ...` naming the line, exit 1.
- `--output` is created before the aggregation starts; if it cannot be created (for example the path is a file), the run fails immediately with `error: ...`, exit 1.
- Empty or header-only input gives header-only output files and exit 0.

## Decisions

- **Spend as integer cents.** Summing 26.8M floats accumulates error; integers are exact. Spend with 0, 1 or 2 decimals (`12`, `1394.6`, `64.29`) is accepted.
- **Half-up rounding with exact integer arithmetic.** CTR and CPA are formatted from integer numerators and denominators, so output never depends on binary floating point and matches the README examples character for character.
- **Ranking on exact ratios.** In the real data every CTR rounds to 0.0275 or 0.0274, so ranking on rounded values would decide the order arbitrarily. Campaigns are ordered on the exact fraction (`fractions.Fraction`).
- **Tie-break by `campaign_id` ascending**, so output is deterministic.
- **Null CPA.** Zero conversions means no CPA: the campaign is excluded from the CPA list and shows an empty CPA cell in the CTR list. A campaign with zero impressions is not rankable for CTR (avoids division by zero; none exist in the real data). Fewer than 10 eligible campaigns are written as-is, with no padding.
- **Skip bad rows instead of aborting**, because one bad line in 26.8M should not discard the job; header and file problems fail fast because they would make every total wrong.
- **`csv.reader` in a single process.** During design, byte-splitting was only about 10% faster and breaks on quoted fields, and chunked reads were no faster with about 4x the memory. The numbers in the Performance section are the final end-to-end measurement and are the ones to rely on.
- **Modules:** `ad_aggregator/parse.py` (streaming, validation, totals), `rank.py`, `format.py`, `cli.py`, with a thin `aggregator.py` entry point.

---

# Original challenge text

# FV-SEC001 - Software Engineer Challenge — Ad Performance Aggregator

## Introduction
This is a data processing challenge for Developer candidates applying to our company.  
You will work with a large CSV dataset (~1GB) containing advertising performance records.

The goal is to evaluate your ability to write clean code, handle large datasets efficiently, optimize performance/memory usage, and design a robust data-processing workflow.

---

## Input Data

### Download the Dataset

1. Download the `ad_data.csv.zip` file from this repository folder
2. Unzip it to get the `ad_data.csv` file (~1GB)
3. Use this CSV file for your solution

```bash
# Example: Unzip the file
unzip ad_data.csv.zip
```

### CSV Schema

| Column         | Type      | Description |
|----------------|-----------|-------------|
| campaign_id    | string    | Campaign ID |
| date           | string    | Date in `YYYY-MM-DD` format |
| impressions    | integer   | Number of impressions |
| clicks         | integer   | Number of clicks |
| spend          | float     | Advertising cost (USD) |
| conversions    | integer   | Number of conversions |

### Example:

| campaign_id | date       | impressions | clicks | spend | conversions |
|-------------|------------|-------------|--------|-------|-------------|
| CMP001      | 2025-01-01 | 12000       | 300    | 45.50 | 12          |
| CMP002      | 2025-01-01 | 8000        | 120    | 28.00 | 4           |
| CMP001      | 2025-01-02 | 14000       | 340    | 48.20 | 15          |
| CMP003      | 2025-01-01 | 5000        | 60     | 15.00 | 3           |
| CMP002      | 2025-01-02 | 8500        | 150    | 31.00 | 5           |

---

# 🎯 Task Requirements

You must build a **console application (CLI)** in any programming language (Python, NodeJS, Go, Java, Rust, etc.) that processes the CSV file and produces aggregated analytics.

---

## 1. Aggregate data by `campaign_id`

For each `campaign_id`, compute:

- `total_impressions`
- `total_clicks`
- `total_spend`
- `total_conversions`
- `CTR` = total_clicks / total_impressions  
- `CPA` = total_spend / total_conversions  
  - If conversions = 0, ignore or return `null` for CPA

---

## 2. Generate two result lists

### **A. Top 10 campaigns with the highest CTR**

Output as CSV format.

**Expected output format (`top10_ctr.csv`):**

| campaign_id | total_impressions | total_clicks | total_spend | total_conversions | CTR    | CPA   |
|-------------|-------------------|--------------|-------------|-------------------|--------|-------|
| CMP042      | 125000            | 6250         | 12500.50    | 625               | 0.0500 | 20.00 |
| CMP015      | 340000            | 15300        | 30600.25    | 1530              | 0.0450 | 20.00 |
| CMP008      | 890000            | 35600        | 71200.75    | 3560              | 0.0400 | 20.00 |
| CMP023      | 445000            | 15575        | 31150.00    | 1557              | 0.0350 | 20.00 |
| CMP031      | 670000            | 20100        | 40200.50    | 2010              | 0.0300 | 20.00 |

### **B. Top 10 campaigns with the lowest CPA**

Output as CSV format. Exclude campaigns with zero conversions.

**Expected output format (`top10_cpa.csv`):**

| campaign_id | total_impressions | total_clicks | total_spend | total_conversions | CTR    | CPA   |
|-------------|-------------------|--------------|-------------|-------------------|--------|-------|
| CMP007      | 450000            | 13500        | 13500.00    | 1350              | 0.0300 | 10.00 |
| CMP019      | 780000            | 23400        | 23400.00    | 2340              | 0.0300 | 10.00 |
| CMP033      | 290000            | 8700         | 10440.00    | 870               | 0.0300 | 12.00 |
| CMP012      | 560000            | 16800        | 21840.00    | 1680              | 0.0300 | 13.00 |
| CMP025      | 320000            | 9600         | 13440.00    | 960               | 0.0300 | 14.00 |

---

## 3. Technical Requirements

- The file is large (~1GB).  
   **Your solution must handle large datasets efficiently with good performance and memory optimization.**
- The program should be runnable via CLI, for example: `python aggregator.py --input ad_data.csv --output results/`

---

# 📬 Submission Instructions

Please submit your **GitHub repository link** via email to: **backoffice@flinters.vn**

Your repository should include:

1. **Source code** in a GitHub repository  
2. Output result files:
   - `top10_ctr.csv`
   - `top10_cpa.csv`
3. A **README.md** including:
   - Setup instructions  
   - How to run the program  
   - Libraries used  
   - Processing time for the 1GB file  
   - Peak memory usage (if measured)
4. *(Optional but recommended)*  
   - Dockerfile  
   - Benchmark logs  
5. **(If used) `PROMPTS.md`** — see [AI Coding Assistants](#-ai-coding-assistants) section below

---

## ✅ Code Quality Expectations

Please write your code carefully. We expect:

- **Correct results** — output must match expected values precisely
- **Clean, readable code** — meaningful names, consistent style, no dead code or commented-out blocks
- **Error handling** — handle missing files, malformed rows, and edge cases gracefully
- **Performance awareness** — the input is ~1GB; your solution must be memory-efficient
- **Tests** — include tests to verify your solution's correctness
- **Documented decisions** — briefly explain non-obvious choices in your README


---

## 🤖 AI Coding Assistants

**We encourage you to use AI coding assistants** such as GitHub Copilot, Claude (Cursor AI, Cline), ChatGPT, or any other AI tools you prefer!

### **If you use AI coding assistants:**
Please include a **`PROMPTS.md`** file in the root of your repository. This helps us understand:
- How you break down problems
- Your communication with AI tools
- Your problem-solving approach

**Requirements for `PROMPTS.md`:**
- Must be a file named exactly `PROMPTS.md` (no other format accepted)
- Paste your prompts **as-is** — raw, unedited, exactly as you typed them
- Do **not** clean up, polish, or rewrite your prompts before submitting

This is **not mandatory** but **highly valued** as it demonstrates your ability to effectively leverage modern development tools.

---

Good luck, and happy coding!
