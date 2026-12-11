# Stepfolio

A Linux mathematics notebook with an infinite canvas for step-by-step derivations. Ask Claude for one step, review its rendered LaTeX, then press Enter to verify and continue. Write notes directly, edit cards in place, create branches, move or merge cards, and export the active derivation to PDF.

## Install

Install Python 3.9+, Node.js 20 or newer with npm, and Chromium (the `chromium` command). For AI-assisted derivations, install Claude Code at `~/.local/bin/claude` and sign in through the CLI.

From the repository folder, run:

```sh
./install.sh
```

Open **Stepfolio** from the Linux applications menu. The installer also creates the command `~/.local/bin/stepfolio`.

## Use

- Select **Ask Claude** to start a derivation. With a step awaiting review, Enter verifies it and sends your follow-up. Shift + Enter inserts a newline.
- Select **Write directly** to enter LaTeX prose and equations yourself. Use **Edit** on a card to change its source.
- Drag a card by its **Move** handle, or drag the canvas background to pan. Use **Fit all** to see the branches.
- Use **Export PDF** and choose **Save as PDF** in the print dialog.

The app saves notebooks under `~/.local/share/Stepfolio/projects/`. Claude-assisted actions send the active notebook context and your prompt through the signed-in Claude CLI.

## Run from source

```sh
npm ci --ignore-scripts
python3 app.py
```

When run from source, notebooks and the Chromium profile live beside the source files. Git ignores these runtime directories.
