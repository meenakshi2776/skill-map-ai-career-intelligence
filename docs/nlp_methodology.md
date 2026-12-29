# NLP methodology

| Component | Type |
|---|---|
| Skill extraction, required or preferred, sections, experience, education | Rule-based |
| Title to role | Rule-based |
| Description to role | Trained model: TF-IDF and logistic regression |
| Role recommendations | Statistical: IDF-weighted vectors and cosine similarity |
| Skill map | Unsupervised: PPMI, clustering and t-SNE |
| Recurring responsibilities | Statistical: phrase frequency compared with other roles |

## Skill extraction

The extractor is **not** a trained model.

1. **Catalogue.** `data/reference/skills.json` lists 213 skills in nine categories, with aliases, exact-case aliases, prerequisites, implied skills and learning material. Add an entry to extend it.
2. **Repair.** Crawled text often loses line breaks ("C#Have", "SQLMust"). Lost breaks are restored.
3. **Clauses.** Text is split at sentences, bullets and headings. A clause is *preferred* if it sits under a heading such as "Nice to have" or uses wording such as "is a plus". Otherwise it is *required*.
4. **Tokens.** Slashes and hyphens separate words. `C++`, `C#`, `.NET` and `Node.js` stay whole.
5. **Matching.** Token sequences are matched against aliases. The longest match wins, so "SQL Server" is not also counted as "SQL".
6. **Context.** R, C, Go, Rust, React, Excel, Spring and Chef need fitting neighbours. "R&D", "go the extra mile" and "Spring 2024" are ignored.

spaCy's `PhraseMatcher` on a blank English vocabulary does the matching, so no language model has to be downloaded. A small dictionary matcher replaces it when spaCy is
missing or when `SKILLMAP_NLP_ENGINE=lookup` is set. A test checks that both return identical results on every annotated excerpt and the sample resume.

Named entity recognition was not used. General models do not label skills, and the memory cost was not justified.

## Role classifier

- Features: TF-IDF on words and word pairs, 12,000 terms.
- Model: multinomial logistic regression with balanced class weights.
- Labels: the title rules. They are weak labels, not human judgements. The title is removed from the text before training.
- Use: only when the title of a pasted job description does not settle the role. The app says when that happens and shows the probabilities.

## Skill map

Skills in at least 70 postings are compared by positive pointwise mutual information of co-occurrence. Average-linkage clustering forms nine regions, or k-means on the t-SNE
positions if a cluster would have fewer than five skills. Regions are placed on a 3 x 3 grid close to their t-SNE positions, and dots are pushed apart until none overlap.
Region names were written by hand.
