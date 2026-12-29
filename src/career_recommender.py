"""Content-based role recommendations from a set of skills."""

from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from .skill_demand import skill_sets
from .utils import PLANNING_ROLES, expand_skills, is_professional


class CareerRecommender:
    """Rank roles by cosine similarity between skill vectors.

    Each role is the average of its postings' binary skill vectors, weighted by inverse document frequency
    so that skills asked for everywhere (SQL, Agile) count less than distinctive ones (Figma, SIEM).
    """

    def __init__(self, jobs: pd.DataFrame, roles: list[str] | None = None, minimum: int = 20):
        sizes = jobs["role"].value_counts()
        self.roles = [r for r in (roles or PLANNING_ROLES) if sizes.get(r, 0) >= minimum]
        self.sizes = {r: int(sizes[r]) for r in self.roles}
        scope = jobs[jobs["role"].isin(self.roles)]
        sets = [{s for s in skills if not is_professional(s)} for skills in skill_sets(scope)]
        frequency = Counter(s for skills in sets for s in skills)
        self.vocabulary = sorted(s for s, n in frequency.items() if n >= 5)
        self._position = {s: i for i, s in enumerate(self.vocabulary)}
        self.idf = np.log((1 + len(sets)) / (1 + np.array([frequency[s] for s in self.vocabulary]))) + 1
        profiles = np.zeros((len(self.roles), len(self.vocabulary)))
        role_index = {r: i for i, r in enumerate(self.roles)}
        for role, skills in zip(scope["role"], sets):
            for s in skills:
                if s in self._position:
                    profiles[role_index[role], self._position[s]] += 1
        for role, i in role_index.items():
            profiles[i] /= self.sizes[role]
        self.shares = profiles
        weighted = profiles * self.idf
        self.profiles = weighted / np.maximum(np.linalg.norm(weighted, axis=1, keepdims=True), 1e-9)

    def vector(self, skills) -> np.ndarray:
        vector = np.zeros(len(self.vocabulary))
        for s in skills:
            if s in self._position:
                vector[self._position[s]] = self.idf[self._position[s]]
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector

    def recommend(self, user_skills, top: int = 5, expand: bool = True) -> pd.DataFrame:
        """Return roles with a similarity from 0 to 1 and the skills that contributed most."""
        columns = ["role", "similarity", "because", "postings"]
        skills = set(expand_skills(user_skills)) if expand else set(user_skills)
        vector = self.vector(skills)
        if not self.roles or not vector.any():
            return pd.DataFrame(columns=columns)
        similarity = self.profiles @ vector
        rows = []
        for i in np.argsort(-similarity)[:top]:
            contribution = self.profiles[i] * vector
            because = [self.vocabulary[j] for j in np.argsort(-contribution)[:4] if contribution[j] > 0]
            rows.append((self.roles[i], float(similarity[i]), because, self.sizes[self.roles[i]]))
        return pd.DataFrame(rows, columns=columns)


def similar_postings(jobs: pd.DataFrame, user_skills, top: int = 10, minimum_skills: int = 4) -> pd.DataFrame:
    """Historical postings whose technical skills overlap most with the user's (Jaccard similarity)."""
    known = {s for s in expand_skills(user_skills) if not is_professional(s)}
    if not known or jobs.empty:
        return jobs.head(0).assign(overlap=[], shared=[])
    rows = []
    for index, skills in zip(jobs.index, skill_sets(jobs)):
        technical = {s for s in skills if not is_professional(s)}
        if len(technical) >= minimum_skills and technical & known:
            rows.append((len(technical & known) / len(technical | known), index, sorted(technical & known)))
    rows.sort(key=lambda r: -r[0])
    chosen = rows[:top]
    return jobs.loc[[r[1] for r in chosen]].assign(overlap=[r[0] for r in chosen], shared=[r[2] for r in chosen])
