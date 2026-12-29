# Data processing

Run `python scripts/build_dataset.py --raw path/to/raw`. The steps live in `src/data_cleaning.py` and are the same ones applied to uploaded files.

1. **Scope.** All Dice postings except sales and recruiting jobs. From Naukri, postings by IT employers plus technology roles elsewhere.
2. **Text cleaning.** HTML, entities, repeated spaces and job-board boilerplate are removed.
3. **Missing values.** Unknown fields stay unknown ("Not stated"). Nothing is imputed.
4. **Duplicates.** Postings with the same title, company and first 400 letters of text are reposts, and one is kept.
5. **Roles.** Ordered keyword rules map a title to one of 18 planning roles or to a general group.
6. **Experience.** Ranges and minimums near experience wording are parsed. When a posting lists several, the largest minimum is used. Levels: 0-1, 2-4, 5-7 and 8+ years.
7. **Location.** Indian city spellings are merged (Bangalore becomes Bengaluru; Noida and Gurgaon become Delhi NCR). US postings keep the state.
8. **Pay.** Only annual ranges are read: "P.A" ranges in rupees and dollar ranges in Dice text. Hourly pay, single figures and implausible ranges are ignored. Currencies are never converted.
9. **Skills.** See [nlp_methodology.md](nlp_methodology.md).
10. **Excerpts.** At most 240 characters, without e-mail addresses, phone numbers or recruiter introductions.

| | Dice | Naukri |
|---|---|---|
| Raw rows | 22,000 | 22,000 |
| In scope | 21,110 | 7,111 |
| Too short | 77 | 28 |
| Duplicates | 1,476 | 157 |
| **Kept** | **19,557** | **6,926** |
| With a usable annual salary | 316 | 972 |
| With experience | 12,424 | 6,925 |
| With at least one skill | 19,141 | 6,682 |

These counts are written to `data/processed/build_report.json` by the script.
