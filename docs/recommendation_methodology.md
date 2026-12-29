# Scores, recommendations and roadmaps

The weights and limits below are design choices of this project. They are not an industry standard, and no score predicts an interview or an offer.

## Role match

1. Take the postings for the role and the chosen country, place and experience. If fewer than 30 remain, filters are dropped one at a time (place, experience, country) and the app says so.
2. **Core skills:** up to 12 technical skills in at least 15% of postings. **Supporting skills:** up to 12 more in at least 5%.
3. Coverage is the share of demand you cover. Each skill weighs as much as the share of postings that mention it.

```
score = 100 x (0.80 x core coverage + 0.20 x supporting coverage)
```

Example: SQL is in 100% of postings, Excel in 50% and Tableau in 50%. A user with only SQL covers 1.0 of 2.0, so core coverage is 50%.

Rules:

- **Languages are alternatives.** Postings usually accept any of several languages, so they count as one skill. The most requested language gives full credit. Others give credit in proportion to their
  demand. JavaScript and TypeScript are separate, because web roles need them in addition.
- **Implied skills.** Django also counts as Python, Tableau also counts as data visualization and business intelligence. The app lists every credit given this way.
- **Professional skills** are listed but not scored, because so many postings name them.

## Job description match

```
score = 100 x (0.80 x required skills found + 0.20 x preferred skills found)
```

Every technical skill in a group counts equally. If only one group exists, it carries the whole score.

## Learning priority

Priority is the share of postings that ask for the skill, multiplied by 1.5 when O*NET flags it as in demand today and by 0.5 when you know a close substitute (another relational database, cloud, dashboard
tool or front-end framework). Another programming language is reduced by up to 70%, in line with your language credit.

## Career recommendations

Each role is the average of its postings' skill vectors, weighted by inverse document frequency. Roles are ranked by cosine similarity with your skills. The app names the skills that contributed most.

## Roadmap

- Up to ten skills are chosen by priority. Two, three or four places (Beginner, Intermediate, Advanced) are kept for skills that O*NET lists as in demand today but the older postings rarely mention.
- O*NET occupations are broad, so a language or framework is suggested only if it fits a language the role already uses.
- Beginner and Intermediate plans add missing prerequisites as steps. Advanced plans assume them and favour specialist skills.
- Prerequisites always come before the skills that need them.
- No durations are promised.

Descriptions, project ideas and links come from the catalogue. Skills without their own text use a general text for their category and say when no resource is listed.
