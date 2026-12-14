# The Lifestyle Atlas — Independent Preview

A standalone visual alternative to `dashboard/app.py`, inspired by the supplied
learning-library templates: `note-skeleton.html`, `note.css`, and the numbered
course-directory row. The original dashboard and its configuration are unchanged.

The preview uses a forest-green gradient masthead, Georgia headings, orange
accents, numbered analysis sections, soft green canvas, and rounded white cards.
The regression tab includes obesity (BMI ≥30 kg/m²) as a fourth outcome.
Depression sensitivity comparisons include the BMI-adjusted fit. Analysis 3 presents
population clustering first and the individual risk profiler below it.

## Open

With the existing FastAPI backend running on port 8000, run from the project root:

```sh
source .venv/bin/activate
streamlit run dashboard/app_editorial.py --server.port 8502 --server.address 127.0.0.1 --theme.primaryColor '#1D5A4B' --theme.backgroundColor '#F3F6F4' --theme.textColor '#1C2925'
```

- Preview: http://127.0.0.1:8502
- Original: http://127.0.0.1:8501

The API URL defaults to `http://127.0.0.1:8000/api/v1`; use `NHANES_API_BASE`
or expand the sidebar to change it. The sidebar starts collapsed to give the
research page more room. No template file or local CSV is read at runtime.

This is an independent snapshot for visual comparison. Future changes to the
original app are not automatically copied into this version. All analysis
requests still use the existing FastAPI service through `httpx` / `request_api`.

![Overview](previews/editorial-overview.jpg)
