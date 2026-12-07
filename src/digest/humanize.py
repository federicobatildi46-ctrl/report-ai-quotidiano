"""Passaggio "Humanizer" sui post LinkedIn: dopo la bozza nel suo stile, una seconda chiamata
`claude -p` applica la skill /humanizer di Federico (config/humanizer/) per togliere i tic da AI
(catalogo Wikipedia "Signs of AI writing"). Non deve mai bloccare niente: se qualcosa va storto
si tiene la bozza originale."""

import re

from digest import CONFIG_DIR
from digest.claude import run_claude

DIR = CONFIG_DIR / "humanizer"
MAX_POST_CHARS = 3000
SCHEMA = {
    "type": "object",
    "properties": {"post": {"type": "string"},
                   "changes": {"type": "array", "items": {"type": "string"}}},
    "required": ["post", "changes"],
}
SYSTEM = ("Sei l'editor di Federico e applichi la sua skill Humanizer a un post LinkedIn in "
          "italiano. Rispondi solo con dati conformi allo schema JSON.")
PROMPT = """Applica la skill Humanizer al post LinkedIn qui sotto.

# La skill
{SKILL}

# Catalogo dei segnali
{CATALOGO}

# Tic tipici di LinkedIn
{LINKEDIN}

# Regole per questo lavoro
- La bozza è già nella voce di Federico: tieni le sue parole, battute, emoji, registro colloquiale.
  Togli solo i tic da AI, con modifiche minime.
- NON cambiare fatti, numeri, nomi, fonti, citazioni, link, hashtag, il senso della tesi né le
  avvertenze oneste (stime, "da verificare", "human in the loop"). Non inventare nulla di nuovo.
- Mantieni la struttura (righe vuote, frecce →, emoji usate come segnaposto visivo) e la CTA finale.
  Testo semplice, senza markdown (niente asterischi o cancelletti oltre agli hashtag).
- Massimo {MAX} caratteri. Se non c'è niente da togliere, restituisci il testo identico.
- Nel campo `post` metti solo il post completo; in `changes` da 0 a 5 righe brevi in italiano
  semplice su cosa hai cambiato.

# Post
{POST}
"""


def _read(name: str) -> str:
    p = DIR / name
    return p.read_text(encoding="utf-8") if p.exists() else ""


def humanize_post(text: str, model: str = "sonnet") -> tuple[str, list[str]]:
    """Ritorna (testo, modifiche). In caso di errore o risultato non valido: (testo originale, [])."""
    text = (text or "").strip()
    if not text or not (DIR / "SKILL.md").exists():
        return text, []
    try:
        prompt = (PROMPT.replace("{SKILL}", _read("SKILL.md"))
                  .replace("{CATALOGO}", _read("segnali-ai.md"))
                  .replace("{LINKEDIN}", _read("linkedin.md"))
                  .replace("{MAX}", str(MAX_POST_CHARS))
                  .replace("{POST}", text))
        out, _ = run_claude(prompt, SCHEMA, system=SYSTEM, model=model, timeout=400)
        new = (out.get("post") or "").strip()
        # sicurezza: niente testi vuoti, troppo lunghi o troppo diversi per dimensione
        if not new or len(new) > max(MAX_POST_CHARS, len(text)) or len(new) < len(text) * 0.5:
            return text, []
        # gli hashtag e i link non devono sparire
        if set(re.findall(r"#\w+", text)) - set(re.findall(r"#\w+", new)) \
                or set(re.findall(r"https?://\S+", text)) - set(re.findall(r"https?://\S+", new)):
            return text, []
        return new, [c.strip() for c in out.get("changes", []) if c.strip()][:5]
    except Exception:  # noqa: BLE001 — l'umanizzazione non deve mai bloccare il post
        return text, []


def humanize_markdown_post(markdown: str, model: str = "sonnet") -> str:
    """Umanizza solo la sezione '## Post' di un file del post, lasciando il resto com'è."""
    m = re.search(r"(##\s*Post\s*\n)(.*?)(?=\n##\s|\Z)", markdown, re.S)
    if not m:
        return markdown
    new, _ = humanize_post(m.group(2), model)
    return markdown[:m.start(2)] + new.strip() + "\n" + markdown[m.end(2):]
