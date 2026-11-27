# Dependency checklist

All dependencies are open source and run on CPU, with no GPU. They are pinned in
`backend/requirements.txt` and `frontend/package.json`. No cloud API and no LLM are used. Internet access
is needed only once, to install packages.

| Package | Version | Licence | Purpose |
|---|---|---|---|
| ortools | 9.14.6206 | Apache-2.0 | CP-SAT constraint optimisation (timetable, teachers, exams, invigilators) |
| fastapi / uvicorn | 0.115.6 / 0.34.0 | MIT / BSD | Local API on 127.0.0.1 |
| pydantic / email-validator | 2.10.4 / 2.4.0 | MIT / Unlicense | Input validation |
| SQLAlchemy / alembic | 2.0.36 / 1.14.0 | MIT | ORM, parameterised SQL, migrations |
| pandas | 3.1.1 | BSD-3 | Benchmark tabulation |
| openpyxl | 3.1.5 | MIT | XLSX import/export |
| python-docx | 1.2.0 | MIT | DOCX import/export |
| pypdf | 7.2.0 | BSD-3 | Text-PDF import |
| reportlab | 5.1.2 | BSD | PDF export |
| argon2-cffi | 25.1.0 | MIT | Argon2id password hashing |
| python-multipart | 0.0.34 | Apache-2.0 | File uploads |
| psutil | 7.2.2 | BSD-3 | Memory measurement in the benchmark |
| pytest / httpx | 9.2.0 / 0.29.0 | MIT / BSD | Tests (dev only) |
| react / react-dom | 18.3.1 | MIT | UI |
| tailwindcss | 3.4.17 | MIT | Styling |
| recharts | 2.15.0 | MIT | Charts |
| @fullcalendar/* | 6.1.15 | MIT | Calendar views |
| lucide-react | 0.468.0 | ISC | Icons |
| vite / typescript | 6.0.7 / 5.7.2 | MIT / Apache-2.0 | Build (dev only) |
| electron | 33.2.1 | MIT | Desktop shell |

Checklist before a release:
- [ ] `scripts/security_audit.py` scores ≥ 90% and the "installed versions match pins" check passes.
- [ ] `pip-audit` / `npm audit` run on a connected machine and reviewed (optional; not part of offline operation).
- [ ] No new dependency added without a licence and size review. The total install stays laptop-sized.
- [ ] No runtime network call. Fonts, icons and the calendar are all bundled; the CSP sets `connect-src 'self'`.
