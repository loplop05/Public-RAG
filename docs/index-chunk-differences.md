# Exact index differences

Companion evidence for [the investigation](index-reproducibility-investigation.md).

All indexes use the same 12 document byte hashes. Only `python_cheatsheet.md`
changes in chunk text or metadata; its chunks are listed in full below.
Word ranges are section-local half-open offsets, not document-wide offsets.

## Document hashes and counts

| Source | SHA-256 (historical = fresh = current file) | Historical | Fresh |
| --- | --- | ---: | ---: |
| `coffee-03-roasting.pdf` | `ec17d248ce79f7b603481ff73137c9415474020f710b0b3382a385c12079291f` | 7 | 7 |
| `coffee-08-drinks.pdf` | `d80ed105b0689ade4ef3861cb05a75254a77e04ea188a25b537b594f25ba3f54` | 6 | 6 |
| `coffee_from_farm_to_cup.pdf` | `47caa38f0bc1d7ac582c65595ede876bce7a2959807c90cd4340607d54d9478d` | 6 | 6 |
| `course.txt` | `62a1e9f04e229b1ec29cb3dc02772b895bd1ed5b522de36f3bb1c26893b90a69` | 18 | 18 |
| `healthy.txt` | `104b9e8acadda92576fdfffbe66ee0f03f6c25bbe8e4fd26251e4e3475f6690f` | 7 | 7 |
| `mechanical_clock_history.pdf` | `97c7ed73cd65ef3602f184aea846dd0c8d29d08640b1c06b5ecf79ee105db545` | 8 | 8 |
| `octopus_biology_and_intelligence.pdf` | `c8d6de47b809674bf4146f3936d4e94ef6bc2ae5dce84b5da1eb72631dd93601` | 8 | 8 |
| `photovoltaic_solar_energy.pdf` | `f546d5310c4eee8f0454a78b4cf438b37710f5f0effe6f8335903bcfe369c7ae` | 6 | 6 |
| `python_cheatsheet.md` | `fe88242b2dc3266e63729841c14a9d18ee5c84587959e953cd41207a1b76f940` | 6 | 9 |
| `silk_road_history.pdf` | `23946151cbed6d1021e6d43377dd02025290c394fb836c0f5d5125e8a0b95dcf` | 7 | 7 |
| `solar_energy_basics.pdf` | `d098e611fb0454adbd1066a531a00ddc2db2707e40f9994093deaab847674205` | 6 | 6 |
| `university_policy.txt` | `93ab43c46bc45bd415112465cded32820ecf4f98bca99679a4cb56c9a17da804` | 9 | 9 |

## Python chunk records

IDs are SHA-256 of `source:chunk_index`; they do not encode text or chunker version.
All records have `source` and `file_name` equal to `python_cheatsheet.md`,
`file_type` equal to `md`, and `word_start` equal to zero. The complete variable
metadata and exact normalized chunk text follow. An empty title is written as `""`.

### Chunk 0

ID: `bc2e7b63ecb1e52e8606ab7770566ca684b063812d0c7bc467c23df35e006178`

Historical: `section_title="Python Data Handling Cheatsheet"`, range `[0, 30)`.

```text
# Python Data Handling Cheatsheet ## Overview This guide covers common Python patterns for working with files and data. It is intended for beginners building data and machine learning projects.
```

Embedding SHA-256: `26628e1db8c5d91332a9c6e0fb33a44b5c70266897d79597f98785e13b8e07ae`.

Fresh: `section_title="Python Data Handling Cheatsheet"`, range `[0, 30)`.

```text
# Python Data Handling Cheatsheet ## Overview This guide covers common Python patterns for working with files and data. It is intended for beginners building data and machine learning projects.
```

Embedding SHA-256: `cea1f24f987504a9461f08dd40d04f16d2ad43dfb3d4cf83f891f73b9f207d02`.

Embedding maximum component delta at this ID: `7.450580596923828e-08`.

### Chunk 1

ID: `2a69e8efa26740f1c539146c4d1e44bdb9d35cd2f7c0ef2281133b52bc5f2c72`

Historical: `section_title="Reading Files"`, range `[0, 22)`.

```text
## Reading Files Use the `with` statement so files close automatically: ```python with open("data.txt", "r", encoding="utf-8") as f: content = f.read() ```
```

Embedding SHA-256: `af1c2c5e80f871644d4b8c866b6a696a7c1ac0951761a4e0d4d5f14a9fa123d5`.

Fresh: `section_title="Reading Files"`, range `[0, 11)`.

```text
## Reading Files Use the `with` statement so files close automatically:
```

Embedding SHA-256: `256d6dd1bd137195678c53f226a2355377f000e8884b0c556d44ff07ffa796e9`.

Embedding maximum component delta at this ID: `0.11698636040091515`.

### Chunk 2

ID: `bf3395d49fc7b0a9332eb3d3a24584cfcc04944b05578e5ee58ece930a802206`

Historical: `section_title=""`, range `[0, 11)`.

```text
For CSV files, `pandas.read_csv("file.csv")` returns a DataFrame. For JSON, use `json.load(f)`.
```

Embedding SHA-256: `c28d225ef37c2194fef16c5e2bbe48993b06f2f52b2b2d083be01ce06c540024`.

Fresh: `section_title=""`, range `[0, 11)`.

```text
```python with open("data.txt", "r", encoding="utf-8") as f: content = f.read() ```
```

Embedding SHA-256: `7d5ab8645640fc5fab0e59fb373f0ad3fe3dbb56c4fced2e91b32800e9d658c1`.

Embedding maximum component delta at this ID: `0.15316559374332428`.

### Chunk 3

ID: `1b63411338e487391622be7f9be1376240e0e5d6c9bb6751fbe85d95ce3acdf9`

Historical: `section_title="Lists and Dictionaries"`, range `[0, 85)`.

```text
## Lists and Dictionaries - A **list** is an ordered, mutable collection: `nums = [1, 2, 3]`. - A **dictionary** stores key-value pairs: `user = {"name": "Ammar", "city": "Amman"}`. - List comprehension builds lists concisely: `squares = [x**2 for x in range(10)]`. ## Common Pandas Operations | Task | Code | |------|------| | First rows | `df.head()` | | Missing values | `df.isna().sum()` | | Filter rows | `df[df["age"] > 18]` | | Group and average | `df.groupby("city")["salary"].mean()` | | Sort | `df.sort_values("score", ascending=False)` |
```

Embedding SHA-256: `187c0e53ce5961c11bc3bb419188d91ac1ea1fdbf907f0be07303ba0ae32ad14`.

Fresh: `section_title=""`, range `[0, 11)`.

```text
For CSV files, `pandas.read_csv("file.csv")` returns a DataFrame. For JSON, use `json.load(f)`.
```

Embedding SHA-256: `2fb11639647ce853a4ab59a503798ada46d0f6a1a7160b3e7ae85fe648dacd2e`.

Embedding maximum component delta at this ID: `0.18315216153860092`.

### Chunk 4

ID: `57599e1bc40f8f3db950e11562fe05667e257a031fe47ed086a4dfc03bb7c646`

Historical: `section_title="Error Handling"`, range `[0, 43)`.

```text
## Error Handling ```python try: value = int(user_input) except ValueError: print("Please enter a number.") ``` ## Virtual Environments Create one with `python -m venv venv`. Activate on Windows with `venv\Scripts\activate` and on macOS/Linux with `source venv/bin/activate`. Install packages with `pip install -r requirements.txt`.
```

Embedding SHA-256: `b59884e2e483d55360d151edde9d2e4361fa75e60690dea1d309a0e0df7eb09f`.

Fresh: `section_title="Lists and Dictionaries"`, range `[0, 42)`.

```text
## Lists and Dictionaries - A **list** is an ordered, mutable collection: `nums = [1, 2, 3]`. - A **dictionary** stores key-value pairs: `user = {"name": "Ammar", "city": "Amman"}`. - List comprehension builds lists concisely: `squares = [x**2 for x in range(10)]`.
```

Embedding SHA-256: `a58449204ae36b58c6ce66bc15935b421d2fb8f477657a0ed9b2b0910ee65cfa`.

Embedding maximum component delta at this ID: `0.20027168840169907`.

### Chunk 5

ID: `8bb84a22065df007aed9a7e55728b29e0123d8ad39e0d7039aad91c0698f909a`

Historical: `section_title="Best Practices"`, range `[0, 38)`.

```text
## Best Practices 1. Use meaningful variable names. 2. Keep functions small and focused on one task. 3. Add type hints for clarity: `def add(a: int, b: int) -> int:`. 4. Never hard-code API keys; use environment variables.
```

Embedding SHA-256: `458ae20a5be7b767c3046df7fdb7ce37a74c5b716f2152d4d402b8a01cd867b7`.

Fresh: `section_title="Common Pandas Operations"`, range `[0, 43)`.

```text
## Common Pandas Operations | Task | Code | |------|------| | First rows | `df.head()` | | Missing values | `df.isna().sum()` | | Filter rows | `df[df["age"] > 18]` | | Group and average | `df.groupby("city")["salary"].mean()` | | Sort | `df.sort_values("score", ascending=False)` |
```

Embedding SHA-256: `2bc00e1791d1ec46eeca42d226b54f93afbb423e8dea527d7d8871eb26027639`.

Embedding maximum component delta at this ID: `0.19732428342103958`.

### Chunk 6

ID: `a1f4439267e43018dd22ac2b089c7a65ede0ce8ecf96d9cdb5f035820864b975`

Historical: absent.

Fresh: `section_title="Error Handling"`, range `[0, 15)`.

```text
## Error Handling ```python try: value = int(user_input) except ValueError: print("Please enter a number.") ```
```

Embedding SHA-256: `47de38bc3b2209490fac9c036570e7379da82748978feb67eb5b659a35de7635`.

### Chunk 7

ID: `8aac1b745820ef63609d08b0fd3358f84c28a557c5820f570b9f82abd591fc94`

Historical: absent.

Fresh: `section_title="Virtual Environments"`, range `[0, 28)`.

```text
## Virtual Environments Create one with `python -m venv venv`. Activate on Windows with `venv\Scripts\activate` and on macOS/Linux with `source venv/bin/activate`. Install packages with `pip install -r requirements.txt`.
```

Embedding SHA-256: `8ff8a9442e6fe0afaf398dc74f5ef8bdcf92cfb9300984fbf7f3d62b48839643`.

### Chunk 8

ID: `93a3c530ac96ed18f357cf7b8be1ded7f4d348a3b5780d493c617ea34d82eb2f`

Historical: absent.

Fresh: `section_title="Best Practices"`, range `[0, 38)`.

```text
## Best Practices 1. Use meaningful variable names. 2. Keep functions small and focused on one task. 3. Add type hints for clarity: `def add(a: int, b: int) -> int:`. 4. Never hard-code API keys; use environment variables.
```

Embedding SHA-256: `a54e6a9e51348b99c1c1a0dfa6e3a6d73bdef9903f62be2144f31b640ae9188e`.

## Other embedding differences

At all 94 shared IDs the stored embedding arrays differ bit-for-bit. For the
89 shared IDs with identical text, the maximum component delta is
`1.043081283569336e-07`, and minimum cosine similarity is
`0.9999999999998261` (NumPy calculation). These are 384-dimensional vectors.
The changed-text IDs additionally have substantive vector differences.
No exact historical library/device/model revision provenance is recorded,
so the cause of the small numerical drift cannot be identified retrospectively.

The full per-ID comparison, including text, metadata, embedding fingerprints,
and numerical deltas for all changed arrays, is retained locally at
`.foundation/investigation/comparison.json`. Regenerate it using
`scripts/compare_indexes.py`; this generated diagnostic artifact is excluded
from Git with the other local verification outputs.
