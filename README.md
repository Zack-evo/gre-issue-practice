# gre-issue-practice

> **This repository is archived. Development moved to
> [Zack-evo/typing-practice](https://github.com/Zack-evo/typing-practice).**
>
> That repository carries this tool, unchanged in behaviour but with portable
> paths and an installer, alongside two more practice engines (English Digest
> and ESL Podcast). Its `gre-issue-practice` command is the same command, and
> the installed name is unchanged:
>
> ```sh
> git clone https://github.com/Zack-evo/typing-practice.git
> cd typing-practice && ./install.sh
> ```
>
> The version here is a snapshot from before per-user decks, timed sessions and
> practice reports were added. It still works; it just will not receive fixes.
> The essays and topic pool live on in the new repository under the same
> licences.

Terminal typing practice for the GRE **Analyze an Issue** essay, in the style of
[`ttyper`](https://github.com/max-niederman/ttyper). Draw a topic, preview one of
three model essays if you want, then type it out at a comfortable font size.

The database ships complete: **159 topics**, each with **three** model essays --
one arguing *for* the statement, one arguing *against*, and one balanced
treatment that concedes both halves. That is 477 essays, all written for this
project.

## Why three stances

The GRE asks you to take a position, and the position you take should be the one
you can argue best. Practising only balanced essays trains one move -- concede
both sides -- and leaves the two committed moves unpractised. Every topic here
offers all three, so you can drill whichever posture you are weakest at.

## Install

```bash
git clone https://github.com/Zack-evo/gre-issue-practice
cd gre-issue-practice
./install.sh
```

That symlinks `gre-issue-practice` into `~/.local/bin`. Pass a directory to put
it somewhere else: `./install.sh ~/bin`.

### Dependencies

| Tool | Needed for | Install |
|---|---|---|
| `python3` | everything | your package manager |
| `tt` (ttyper) | the typing session | `cargo install ttyper` |
| `bat` | pretty preview paging | your package manager |
| `kitty` | the font-size switch | optional; needs `allow_remote_control yes` |

`bat` falls back to `cat`, and the font switch is skipped silently outside
kitty, so the only hard requirements are `python3` and `tt`.

## Use

```bash
gre-issue-practice              # random topic, no repeats until the deck is empty
gre-issue-practice 042          # a specific topic
gre-issue-practice -l           # list all topics, marked F A B by stance
gre-issue-practice -c           # check every paragraph fits one screen
gre-issue-practice -s           # how many topics have for/against pairs
gre-issue-practice -h           # help
```

After the topic is shown you get a menu:

```
Which essay?  [1] for   [2] against   [3] balanced   Enter: start typing   (loaded: for)
```

Press `1`, `2`, or `3` to preview that stance. The menu comes back, so you can
read *for*, then *against*, then press Enter to type the last one you looked at.
Enter at any point starts typing whatever is loaded. Only stances that exist for
that topic are offered.

If you just hit Enter on consecutive draws, the default stance alternates
between *for* and *against* so you do not spend a week on one pole.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GRE_PRACTICE_DATA` | repo `data/` | directory holding the two `.jsonl` files |
| `GRE_PRACTICE_FONT` | `18` | type size during practice (kitty only) |

Deck state lives in `$XDG_STATE_HOME/gre-issue-practice/` and the typing cache in
`$XDG_CACHE_HOME/gre-issue-practice/`. Both are safe to delete; deleting the
state file just reshuffles the deck.

## Rebuilding the topic list

The shipped `data/gre_issue_pool.jsonl` is already built, so you only need this
if you want to regenerate it:

```bash
curl -L -o data/issue-pool.pdf https://www.ets.org/pdfs/gre/issue-pool.pdf
gre-issue-practice --build
```

`--build` accepts an explicit path too. It needs `pdftotext` (poppler-utils).
The rebuild reproduces the committed JSONL byte for byte.

## Data format

`data/gre_issue_pool.jsonl`, one topic per line:

```json
{"flag": "001", "statement": "...", "instruction": "...", "type": "recommendation"}
```

`data/gre_issue_essays.jsonl`, one essay per line:

```json
{"flag": "001", "stance": "for", "type": "...", "statement": "...",
 "instruction": "...", "note": "...", "essay": "..."}
```

`note` is a one-line summary of the essay's thesis, shown above the menu but not
typed. `stance` is `for`, `against`, or `balanced`.

## Checks

`gre-issue-practice -c` verifies that no paragraph exceeds one screen at the
typing font (20 lines at 75 columns). Current state:

```
topics: 159   essays: 477   paragraphs: 3064
longest paragraph: 11 lines (001/balanced)
over the limit  : 0
needs sanitizing: 0
```

## Licence

Code is MIT (see `LICENSE`). The 477 model essays are CC BY 4.0 (see
`LICENSE-ESSAYS`). The topic statements are reproduced from ETS's public
practice pool -- see `NOTICE`.
