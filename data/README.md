# Company data inbox

Put approved support documents in this folder. No company ERP data is included
in this starter project. Supported formats are Markdown (`.md`), plain text (`.txt`), and Word
(`.docx`). Markdown and text files require YAML front matter. DOCX files require
a companion `<document>.docx.yaml` metadata file, for example:

```text
employee-guide.docx
employee-guide.docx.yaml
```

Markdown and text documents must start with YAML front matter that identifies
their access level:

```text
---
title: Example support procedure
authority_level: 3
---
Document text goes here.
```

Authority levels are `1` (IT/CEO/CTO), `2` (Heads/BD heads/Manager), and `3`
(all other users). A user can retrieve documents at their level or a broader
level (a higher number). Under the current approved policy, all indexed
documents are available to all three tiers and use level `3`.
