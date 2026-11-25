# Manuals inbox

Place ERPNext manuals and approved internal procedures here. The ingestion
command accepts `.md` and `.txt` files with YAML front matter, plus `.docx`
files with an explicit `<document>.docx.yaml` sidecar:

```yaml
title: Employee guide
authority_level: 3
```

The current policy assigns level `1` to IT/CEO/CTO, level `2` to Heads/BD
heads/Manager, and level `3` to all other users. All currently approved
documents are available to all tiers, so their metadata uses level `3`.

For an answer-time PDF download, add a PDF beside its DOCX using the same base
filename (for example, `guide.docx` and `guide.pdf`). The DOCX provides
retrieval text; the PDF is only a downloadable reference and is not indexed.

Do not add secrets, API keys, passwords, or data that is not approved for this
assistant.
