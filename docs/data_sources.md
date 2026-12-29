# Data sources

Licences were checked on the original pages in December 2026.

| Source | What is used | Period | Licence |
|---|---|---|---|
| [U.S. Technology Jobs on Dice.com](https://www.kaggle.com/datasets/PromptCloudHQ/us-technology-jobs-on-dicecom), PromptCloud | 22,000 raw postings, 19,557 kept | Published on Kaggle in 2017; posting dates are relative | CC BY-SA 4.0 |
| [Jobs on Naukri.com](https://www.kaggle.com/datasets/PromptCloudHQ/jobs-on-naukricom), PromptCloud | 22,000 raw postings, 6,926 kept | January 2015 to January 2017 | CC BY-NC-SA 4.0 |
| [O*NET 30.3 Database](https://www.onetcenter.org/database.html), U.S. Department of Labor | Technology skills flagged "in demand", occupation descriptions | 2026 release | CC BY 4.0 |
| [Job Postings Index](https://github.com/hiring-lab/job_postings_tracker), Indeed Hiring Lab | Four technology sectors in six countries, every second week | February 2020 to 4 December 2026 | CC BY 4.0 |

The build used copies of the raw files on GitHub, because Kaggle downloads need an account:

- Dice: `rayswebpresence/jobskills`, file `dice_com-job_us_sample.csv`
- Naukri: `vikashjha2050/Job-recommendation-system`, file `naukri_com-job_sample.csv`
- O*NET extracts for computer occupations: `malifrs/jobdesc-classifier`, folder `training`

File names and row counts match the Kaggle pages. The O*NET release number is the one stated by that repository.

## Licence duties

- `data/processed/jobs_dice.parquet` is an adaptation of the Dice dataset and is shared under CC BY-SA 4.0.
- `data/processed/jobs_naukri.parquet` is an adaptation of the Naukri dataset and is shared under CC BY-NC-SA 4.0. **It may not be used commercially.** To use the project
  commercially, delete that file; the app runs on the rest.
- Changes made: filtering, cleaning, duplicate removal, normalisation and derived columns. Full descriptions are not redistributed, only short excerpts with contact details removed.
- This project includes information from the O*NET 30.3 Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), used under the CC BY 4.0
  licence. O*NET is a trademark of USDOL/ETA. The project has modified some of this information. USDOL/ETA has not approved, endorsed or tested these modifications.
- The Overpass typeface is included under the SIL Open Font License (`static/Overpass-OFL.txt`).

## Limitations

- The postings are old. They predate wide use of PyTorch, Power BI, Snowflake or generative AI. O*NET flags are shown beside them to correct for this.
- They come from two job boards and two countries, and were sampled by the crawler, not at random. Counts must not be read as market size.
- AI/ML Engineer (82) and Data Scientist (111) have few postings.
- O*NET describes the US labour market and broad occupations. The mapping from its occupations to the 18 roles is this project's own.
- The Hiring Lab data bundled here does not cover India.

## Synthetic and user data

`data/sample/` holds a fictional resume, a fictional job description and 12 synthetic listings. The listings carry "Synthetic demonstration record" in their source column.
Uploaded listings are labelled "Uploaded" and are never mixed into the bundled files.

Sources that were considered and left out: datasets without a clear licence, live job boards that forbid automated access, and ESCO, whose skill list overlaps with the catalogue but has no demand flags.
