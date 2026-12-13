# scroll-count

GitHub stats for the modern developer: press Enter for Claude, then scroll your phone.

Your webcam watches your thumb and counts every doomscroll flick. A Claude Code hook counts every prompt you send. Both feed a **Doomscroll Graph** card for your GitHub profile README, styled like the commit graph but tracking your actual output.

Your contribution graph isn't touched. Events stay on your machine, and only the rendered SVG is pushed, to a separate `stats` branch under a bot identity. GitHub only counts commits on a repo's default branch, so the card never shows up as your activity.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The hand-tracking model (~8 MB) downloads on first run.

## Track scrolls

```bash
.venv/bin/python -m scrollcount watch --dry-run   # tune first, saves nothing
.venv/bin/python -m scrollcount watch             # the real thing
```

- On macOS, allow camera access for your terminal (System Settings → Privacy & Security → Camera).
- The preview shows your thumb's live position (`R:+0.42`). If a scroll doesn't register, lower `--threshold` (default `0.35`). If it counts typing, raise it.
- `--direction up|down|any` picks which flick direction counts as a scroll.
- Scrolls are logged to `data/events.jsonl` (local only). The card on GitHub updates every 5 min (`--push-every`) and on exit.

## Count Claude "Enter" presses

Add a `UserPromptSubmit` hook to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [ { "type": "command",
        "command": "cd /Users/maste/Desktop/scroll-count && .venv/bin/python -m scrollcount record enter" } ] }
    ]
  }
}
```

The hook only records a timestamp. Your prompt text is never stored.

## Put it in your profile README

1. Create a GitHub repo called `scroll-count` (public, so the image loads) and add it as `origin`.
2. Run `.venv/bin/python -m scrollcount sync` once. This creates the `stats` branch with the card.
3. In your profile README (the `<username>/<username>` repo), add:
   ```md
   ![doomscroll graph](https://raw.githubusercontent.com/<username>/scroll-count/stats/scroll-graph.svg)
   ```

GitHub caches README images, so the card can take a few minutes to refresh.

## Other commands

```bash
python -m scrollcount stats    # print your stats and rank
python -m scrollcount render   # regenerate the SVG
python -m scrollcount sync     # render + publish card to the stats branch
```
