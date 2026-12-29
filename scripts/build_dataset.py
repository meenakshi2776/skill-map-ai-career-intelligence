"""Rebuild data/processed and data/reference from the original public files.

Usage:
    python scripts/build_dataset.py --raw path/to/raw

The raw folder must hold these files (see docs/data_sources.md for where to get them):
    dice_com-job_us_sample.csv, naukri_com-job_sample.csv, software_skills_15.csv,
    occupation_data_15_filtered.csv, job_postings_by_sector_<CC>.csv
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.manifold import TSNE
from sklearn.metrics.pairwise import cosine_similarity

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import data_cleaning as dc  # noqa: E402
from src.skill_extractor import SkillExtractor, split_clauses  # noqa: E402
from src.utils import (  # noqa: E402
    NOT_STATED, PLANNING_ROLES, PROCESSED, REFERENCE, is_professional, load_catalogue,
)

ROLE_SOC = {
    "AI/ML Engineer": ["15-1221.00", "15-2051.00"], "Data Scientist": ["15-2051.00"], "Data Analyst": ["15-2051.01"],
    "Python Developer": ["15-1252.00"], "Backend Developer": ["15-1252.00"],
    "Frontend Developer": ["15-1254.00", "15-1255.00"], "Full Stack Developer": ["15-1252.00", "15-1254.00"],
    "Cloud Engineer": ["15-1299.08"], "Cybersecurity Analyst": ["15-1212.00"], "Business Analyst": ["15-1211.00"],
    "Data Engineer": ["15-1243.00", "15-1243.01"], "DevOps Engineer": ["15-1299.08"], "Mobile Developer": ["15-1252.00"],
    "QA Engineer": ["15-1253.00"], "UI/UX Designer": ["15-1255.00"], "Network & Systems Engineer": ["15-1244.00"],
    "Database Administrator": ["15-1242.00"], "Project Manager": ["15-1299.09"],
}
SECTORS = ["Software Development", "Data & Analytics", "IT Systems & Solutions",
           "IT Infrastructure, Operations & Support"]
MAP_WIDTH, MAP_HEIGHT = 1020, 780
# Region names on the skill map. A cluster takes the name of the first anchor skill it contains.
REGION_ANCHORS = {
    "Selenium": "Java, testing and delivery", "Cisco": "Networks and security", "SSRS": "Databases and reporting",
    "jQuery": "Web front end", "Ansible": "Cloud and automation", "Statistics": "Data science and algorithms",
    "iOS development": "Mobile and APIs", "Visio": "Business systems", "Hadoop": "Big data",
}
VERBS = set("""analyze analyse architect assist automate build collaborate conduct configure coordinate create define deliver
deploy design develop document drive ensure evaluate gather identify implement install integrate investigate lead maintain manage
mentor monitor optimize perform plan prepare present produce provide recommend report research resolve respond review support test
track train translate troubleshoot update validate write""".split())
STOP = set("the a an of to in for and with on our your all as by from at or new other various high quality is are be will "
           "that this it their any etc best practices subject matter team members key ability experience years must have including such work working".split())


def from_dice(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path)
    # Sales and recruiting listings on Dice are not technology vacancies.
    raw = raw[~raw["jobtitle"].str.contains(dc.ROLE_RULES[0][1], case=False, regex=True)]
    text = raw["jobdescription"].map(dc.clean_text)
    jobs = pd.DataFrame({
        "job_id": "dice-" + raw["uniq_id"].str[:12], "title": raw["jobtitle"].str.strip(), "company": raw["company"],
        "description": text, "skills_text": raw["skills"].where(raw["skills"].str.len() < 600).fillna(""),
        "country": "United States", "location": raw["joblocation_address"].map(dc.normalise_us_location),
        "employment_type": raw["employmenttype_jobstatus"].map(dc.normalise_employment),
        "posted": None, "source": "Dice.com (US)",
    })
    years = (raw["jobtitle"] + " . " + text).map(dc.parse_experience)
    pay = text.map(dc.parse_usd_salary)
    return add_ranges(jobs, years, pay, "USD")


def from_naukri(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path).dropna(subset=["jobdescription", "jobtitle"])
    text = raw["jobdescription"].map(dc.clean_text)
    jobs = pd.DataFrame({
        "job_id": "naukri-" + raw["uniq_id"].str[:12], "title": raw["jobtitle"].str.strip(), "company": raw["company"],
        "description": text, "skills_text": "", "industry": raw["industry"].fillna(""),
        "country": "India", "location": raw["joblocation_address"].map(dc.normalise_india_location),
        "employment_type": NOT_STATED,
        "education_text": raw["education"].str.extract(r"UG:(.*?)PG:")[0].fillna(""), "posted": raw["postdate"].astype(str).str[:7].where(raw["postdate"].notna()),
        "source": "Naukri.com (India)",
    })
    jobs = add_ranges(jobs, raw["experience"].map(dc.parse_experience), raw["payrate"].map(dc.parse_inr_salary), "INR")
    # Naukri covers every industry. Keep postings from IT employers and technology roles elsewhere.
    role = jobs["title"].map(dc.assign_role)
    keep = jobs.pop("industry").str.contains("IT-Software") | role.isin(PLANNING_ROLES)
    return jobs[keep & (role != "Other")]


def add_ranges(jobs, years, pay, currency):
    jobs["experience_min"], jobs["experience_max"] = [y[0] for y in years], [y[1] for y in years]
    jobs["salary_min"], jobs["salary_max"] = [p[0] for p in pay], [p[1] for p in pay]
    jobs["currency"] = pd.Series(currency, index=jobs.index).where(jobs["salary_min"].notna())
    return jobs


def role_responsibilities(jobs: pd.DataFrame, top: int = 7) -> dict:
    """Topics that recur in duty statements (clauses opening with an action verb) for each role.

    A topic is a pair of adjacent content words. It is kept when it is common in the role and at least
    1.4 times as common there as across all roles. One real duty statement is stored as an example.
    """
    counts, overall, sizes, clauses = {}, Counter(), Counter(), {}
    for role, text in zip(jobs["role"], jobs["description"]):
        sizes[role] += 1
        found = set()
        for clause, _ in split_clauses(text):
            words = re.findall(r"[A-Za-z][A-Za-z+#.]*", clause)
            if not 5 <= len(words) <= 60 or words[0].lower() not in VERBS:
                continue
            lowered = [w.lower().rstrip(".") for w in words]
            pairs = {(x, y) for x, y in zip(lowered[1:], lowered[2:])
                     if x not in STOP and y not in STOP and len(x) > 2 and len(y) > 2 and y not in VERBS}
            found |= pairs
            if 7 <= len(words) <= 20 and role in PLANNING_ROLES and clause == dc.make_excerpt(clause):
                clauses.setdefault(role, []).append((clause.strip(" .,;"), pairs))
        counts.setdefault(role, Counter()).update(found)
        overall.update(found)
    total, result = sum(sizes.values()), {}
    for role in PLANNING_ROLES:
        n, scored = sizes[role], {}
        for pair, c in counts.get(role, Counter()).items():
            lift = (c / n) / (overall[pair] / total)
            if c >= max(3, 0.006 * n) and lift >= 1.4:
                scored[pair] = (c / n) * min(lift, 6)
        used, chosen, shown = set(), [], set()
        for pair in sorted(scored, key=scored.get, reverse=True):
            if used & set(pair):
                continue
            examples = [(sum(scored.get(p, 0) for p in pairs) / len(pairs) ** 0.5, text)
                        for text, pairs in clauses.get(role, []) if pair in pairs and text not in shown]
            if not examples:
                continue
            used |= set(pair)
            shown.add(max(examples)[1])
            c = counts[role][pair]
            chosen.append({"topic": " ".join(pair), "postings": c, "share": round(c / n, 4),
                           "example": max(examples)[1]})
            if len(chosen) == top:
                break
        result[role] = {"postings": n, "items": chosen}
    return result


def spread_points(points: np.ndarray, radii: np.ndarray, half: np.ndarray, steps: int = 500) -> np.ndarray:
    """Push overlapping circles apart inside an ellipse with the given half-axes."""
    points = points.copy()
    for _ in range(steps):
        delta = points[:, None] - points[None]
        distance = np.linalg.norm(delta, axis=2) + np.eye(len(points))
        overlap = np.maximum(radii[:, None] + radii[None] + 13 - distance, 0) * (1 - np.eye(len(points)))
        points += 0.35 * (delta / distance[..., None] * overlap[..., None]).sum(axis=1)
        reach = np.linalg.norm(points / half, axis=1)
        points /= np.maximum(reach, 1)[:, None]
    return points


def build_skill_map(jobs: pd.DataFrame, minimum: int = 70, regions: int = 9) -> dict:
    """Group technical skills that are requested together and lay the groups out as a map.

    1. PPMI on posting co-occurrence, then cosine similarity between skills.
    2. Average-linkage clustering into regions.
    3. t-SNE gives raw positions. Each region is assigned to the nearest free cell of a 3 x 3 grid, and its skills keep
       their relative t-SNE positions inside the cell, pushed apart so that no two dots overlap.
    """
    sets = [set(a) | set(b) for a, b in zip(jobs["required_skills"], jobs["preferred_skills"])]
    counts = Counter(s for skills in sets for s in skills if not is_professional(s))
    names = [s for s, c in counts.most_common() if c >= minimum]
    position = {s: i for i, s in enumerate(names)}
    matrix = np.zeros((len(sets), len(names)), dtype=np.float32)
    for row, skills in enumerate(sets):
        for s in skills:
            if s in position:
                matrix[row, position[s]] = 1
    together = matrix.T @ matrix
    share = np.diag(together) / len(sets)
    ppmi = np.maximum(np.log(np.maximum(together / len(sets), 1e-9) / np.outer(share, share)), 0)
    np.fill_diagonal(ppmi, ppmi.max(axis=1))
    distance = np.clip(1 - cosine_similarity(ppmi), 0, None)
    raw = TSNE(metric="precomputed", init="random", perplexity=9, random_state=7).fit_transform(distance)
    labels = AgglomerativeClustering(n_clusters=regions, metric="precomputed", linkage="average").fit_predict(distance)
    if np.bincount(labels).min() < 5:  # average linkage can leave tiny groups; cluster the t-SNE positions instead
        labels = KMeans(regions, n_init=20, random_state=7).fit_predict(raw)

    cell = np.array([MAP_WIDTH / 3, MAP_HEIGHT / 3])
    centres = np.array([raw[labels == r].mean(axis=0) for r in range(regions)])
    scaled = (centres - centres.min(axis=0)) / np.ptp(centres, axis=0) * 2
    cells = np.array([(x, y) for y in range(3) for x in range(3)])
    rows, columns = linear_sum_assignment(((scaled[:, None] - cells[None]) ** 2).sum(axis=2))
    radii = 0.5 * (7 + 30 * np.sqrt([counts[s] / counts[names[0]] for s in names]))
    final = np.zeros_like(raw)
    for region, target in zip(rows, columns):
        mask = labels == region
        local = raw[mask] - (raw[mask].min(axis=0) + raw[mask].max(axis=0)) / 2
        half = cell * np.array([0.38, 0.325])
        local = local / np.maximum(np.abs(local).max(axis=0), 1e-6) * half * 0.9
        final[mask] = spread_points(local, radii[mask], half) + (cells[target] + 0.5) * cell

    region_names = {}
    for region in range(regions):
        members = {s for s, r in zip(names, labels) if r == region}
        anchor = next((label for a, label in REGION_ANCHORS.items() if a in members), None)
        region_names[region] = anchor or " and ".join([s for s in names if s in members][:2])
    return {"regions": region_names, "postings": len(sets), "width": MAP_WIDTH, "height": MAP_HEIGHT, "skills": [
        {"skill": s, "x": round(float(x), 1), "y": round(float(y), 1), "size": round(float(2 * r), 1), "postings": counts[s],
         "region": int(g)} for s, (x, y), r, g in zip(names, final, radii, labels)]}


def build_onet(raw: Path) -> None:
    skills = pd.read_csv(raw / "software_skills_15.csv")
    to_skill = {name: s.name for s in load_catalogue().values() for name in s.onet}
    skills["skill"] = skills["Workplace Example"].map(to_skill)
    rows = [
        {"role": role, "skill": s, "occupation": t, "soc": c}
        for role, codes in ROLE_SOC.items()
        for c, t, s in skills[skills["O*NET-SOC Code"].isin(codes) & (skills["In Demand"] == "Y")]
        .dropna(subset=["skill"])[["O*NET-SOC Code", "Title", "skill"]].itertuples(index=False)
    ]
    pd.DataFrame(rows).drop_duplicates(["role", "skill"]).to_csv(REFERENCE / "onet_in_demand.csv", index=False)
    titles = skills.drop_duplicates("O*NET-SOC Code").set_index("O*NET-SOC Code")["Title"]
    described = pd.read_csv(raw / "occupation_data_15_filtered.csv").set_index("O*NET-SOC Code")["Description"]
    pd.DataFrame([
        {"role": role, "soc": c, "occupation": titles.get(c, ""), "description": described.get(c, "")}
        for role, codes in ROLE_SOC.items() for c in codes if c in titles.index
    ]).to_csv(REFERENCE / "onet_occupations.csv", index=False)


def build_index(raw: Path) -> None:
    frames = []
    for path in sorted(raw.glob("job_postings_by_sector_*.csv")):
        data = pd.read_csv(path, parse_dates=["date"])
        data = data[(data["variable"] == "total postings") & data["display_name"].isin(SECTORS)]
        frames.append(data[(data["date"].max() - data["date"]).dt.days % 14 == 0])
    out = pd.concat(frames).rename(columns={"jobcountry": "country", "display_name": "sector",
                                            "indeed_job_postings_index": "index"})
    out[["date", "country", "sector", "index"]].to_csv(REFERENCE / "indeed_postings_index.csv", index=False,
                                                       float_format="%.1f")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--with-text", type=Path, help="also save full text here, for model training")
    args = parser.parse_args()
    extractor = SkillExtractor(engine="lookup")
    report, full = {}, []
    for name, loader, filename in (("dice", from_dice, "dice_com-job_us_sample.csv"),
                                   ("naukri", from_naukri, "naukri_com-job_sample.csv")):
        jobs = loader(args.raw / filename)
        in_scope = len(jobs)
        jobs = jobs[jobs["description"].str.len() >= 80]
        usable = len(jobs)
        jobs = dc.remove_duplicates(jobs)
        jobs = dc.enrich(jobs, extractor)
        report[name] = {"raw_rows": 22000, "in_scope": in_scope, "too_short": in_scope - usable,
                        "duplicates": usable - len(jobs), "kept": len(jobs),
                        "with_salary": int(jobs["salary_min"].notna().sum()),
                        "with_experience": int(jobs["experience_min"].notna().sum()),
                        "with_skills": int((jobs["required_skills"].str.len() + jobs["preferred_skills"].str.len() > 0).sum())}
        jobs.reindex(columns=dc.COLUMNS).to_parquet(PROCESSED / f"jobs_{name}.parquet", index=False, compression="zstd")
        full.append(jobs)
        print(name, report[name], flush=True)
    everything = pd.concat(full, ignore_index=True)
    (PROCESSED / "role_responsibilities.json").write_text(json.dumps(role_responsibilities(everything), indent=1))
    (PROCESSED / "skill_map.json").write_text(json.dumps(build_skill_map(everything), indent=1))
    (PROCESSED / "build_report.json").write_text(json.dumps(report, indent=1))
    if args.with_text:
        everything.to_parquet(args.with_text, index=False, compression="zstd")
    build_onet(args.raw)
    build_index(args.raw)


if __name__ == "__main__":
    main()
