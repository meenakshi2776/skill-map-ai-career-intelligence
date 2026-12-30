# Testing

```bash
pip install -r requirements-dev.txt
pytest
ruff check .
```

228 tests, all passing on 30 December 2026 with Python 3.13.

| File | Covers |
|---|---|
| `test_data_loader.py` | Bundled data, CSV validation, cleaning rules, title rules, experience, locations, contact removal |
| `test_skill_extraction.py` | Spelling variants, false positives, required or preferred, both engines, published scores |
| `test_skill_gap.py` | Scores against hand calculations, limits, filters, empty data, job description match |
| `test_resume_parser.py` | PDF, DOCX and TXT resumes, twelve kinds of invalid file, job description parsing |
| `test_recommendations.py` | Recommendations, roadmaps for 18 roles at three levels, role comparison, salaries, classifier |
| `test_app.py` | Every page with no skills, with skills, with uploaded data and with a single listing; uploads, buttons and saved progress |

`test_app.py` runs the real pages through Streamlit's testing framework. The pages were also walked through in Chromium at desktop and phone widths to check charts and layout, which automated tests do not judge.

GitHub Actions runs the tests on every push to `main`. The separate **Live check** workflow tests the deployed site, as described in [deployment.md](deployment.md).
