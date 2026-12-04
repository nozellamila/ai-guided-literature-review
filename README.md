# AI-guided literature review

[Leia em português](README.pt-BR.md)

A tool that guides you through a literature review with an AI, in eight fixed steps, so the AI
speeds the work up without making it less trustworthy.

You talk to Claude in a normal chat. Claude explains each step and asks you to decide what matters:
your question, what counts as a relevant paper, which papers the search must find. A separate AI
model then reads the abstracts and proposes which papers fit, twice and independently. The tool
checks those proposals instead of trusting them, shows you every record on one page, and records
your final decision for each paper. Nothing can be skipped, and a change to something agreed
earlier is caught and stops the review. This guards against accidents and honest mistakes, not
against someone set on cheating: whoever can edit the files can also edit the record that protects
them.

**Tested on a paid Claude plan.** The free plan has not been tested yet. If you try it, please tell
us how it went (see [Problems and questions](#problems-and-questions)).

## Why not just ask a chatbot for papers?

A chat model writes the most likely continuation of what you typed. Ask it for papers supporting
an idea and it tends to agree with you, and it can produce references that look real and are not.
This tool keeps the useful part, an AI reading hundreds of abstracts quickly, and puts around it
the habits of a careful review: criteria fixed before searching, a real database search anyone can
rerun, two independent screeners, a check that every quote is really in its abstract, and the
decisions left to you.
The rules it follows, and how each is enforced, are in [RULES.md](RULES.md).

## The eight steps

| Step | What you do | Why it exists |
|---|---|---|
| 1. Question | Write your question in one sentence | A review answers one question, decided before looking |
| 2. Criteria | Say what makes a paper relevant, what excludes it, and what would count *against* your idea | So the results cannot reshape what counts; a review that only looks for support finds support |
| 3. Known papers | Give at least one paper the search must find | Proves the search reaches the right literature |
| 4. Search | Agree the search words with Claude | The exact query is saved and run in titles and abstracts on every source, so anyone can rerun it (databases grow, so later counts may differ) |
| 5. Screen | Wait a few minutes | Two AI screeners read every abstract independently |
| 6. Check | Read the result | The tool checks the screeners: every quote, and the known papers |
| 7. Results | Open the page and the sheet | Every record, disagreements first, nothing summarised away |
| 8. Decisions | Decide each candidate, with a reason | The AI proposes; you decide |

## What the results look like

![An example results page](docs/results-page.png)

*Part of an example results page, made with invented papers: the full page also lists its caveats
and how the review was run, above the records. The answers of the two AI screeners sit side
by side; each inclusion shows the words it quoted and whether they were found in the abstract.
Disagreements come first. The last column is your decision. (The page is in the language chosen
for the review.)*

## What you need

- A Claude account and the Claude desktop app (the step that gives the tool your keys has only been
  tested there). Tested on a paid plan; the free plan has not been tested yet.
- One chat for the whole review: you start it in a new chat and continue in that same chat until
  the end.
- A free Google Gemini API key (for the screening model).
- A free OpenAlex API key (for the search). Recommended, not required: without it the search still
  works, on a free daily allowance shared with everyone using the same network.
- About 15 minutes for the setup, once.

An API key is like a password that lets a program use a service on your behalf. Keep yours
private, and **never paste a key into a chat**: the setup below gives it to the tool without the
chat ever seeing it.

## Setup in the Claude app (no programming needed)

The menu names below are the ones in the Claude desktop app with its menus in English.

1. **Get a Gemini key.** Google's guide [Getting started](https://aistudio.google.com/docs/get-started)
   explains it. In short: sign in at <https://aistudio.google.com/api-keys> with a Google account.
   New users often find a key already there, ready to copy; otherwise click *Create API key* and
   follow the dialog. Keep the key somewhere private. If Google asks you to verify something before
   the key works on the free allowance, its guide explains how.
2. **Get an OpenAlex key** (optional, see above). Create a free account at <https://openalex.org>.
   Click your name in the top right corner, then *Settings*, then *API key*, and copy the key.
3. **Download the tool.** Get the file `ai-guided-literature-review.zip` from this project's
   [Releases page](https://github.com/nozellamila/ai-guided-literature-review/releases) (or from the person who shared it with you). Do not unzip it.
4. **Turn on files.** Click your name at the bottom left, then *Settings*, then *Capabilities*,
   and turn on *Create and edit files*.
5. **Allow the three websites the tool uses.** On the same *Capabilities* page, under *Allowed
   websites*, click *Manage*, then *Add website*, once for each of these, typed exactly as shown:
   `api.openalex.org`, `www.ebi.ac.uk`, `generativelanguage.googleapis.com`.
6. **Give the tool your keys, safely.** The keys go into an *environment*: the settings of the
   place where Claude runs the tool, including the secrets it may use. Open a chat. In its bottom
   left corner is the environment picker: click its arrow, then the gear next to *Default*. Open
   *Network secrets* and click *+ Add secret*. Add one secret for each key:
   - *Secret type*: **Bearer** (the usual way a website receives a key);
   - *Allowed websites* (same name as the setting in step 5, but here it says which website
     receives this key): `generativelanguage.googleapis.com` for the Gemini key, or
     `api.openalex.org` for the OpenAlex key (skip that one if you have no OpenAlex key);
   - *Value*: the key itself.

   Leave *Header name* and *Prefix* as they are. The preview should read
   `Authorization: Bearer ***`. Click *Add*. The app then adds the key to the tool's requests on the way out;
   neither the chat nor the tool ever sees it. Do **not** use the *Environment variables* section
   for keys: anyone using the environment can see those values.
7. **Install the tool.** In the sidebar, click *Plugins*, then *Add*, then *Upload plugin*. Choose
   the zip file and click *Upload*. A success message confirms it.
8. **Start.** Open a new chat and look at the environment picker in its bottom left corner. A new chat
   may start on another environment, so switch it to **Default**. Type: *"I want to start a
   literature review."* You know the tool has started when Claude asks you to agree a short name
   for the review (for example `sleep-and-memory`) and the language of the results page.

**One review lives in one chat.** Each new chat starts empty, so to continue a review another day,
reopen the same chat. At the results step (step 7), Claude offers the review folder for download:
keep it as your own copy.

What has been tested: the steps above on the Claude desktop app (menus in English), *Default*
environment, paid plan, December 2026; on the web app, the allowed websites. Not yet tested:
network secrets on the web app, and the free plan.

## Setup in Claude Code (for people comfortable with a terminal)

```bash
git clone <this repository>
cd ai-guided-literature-review
cp .env.example .env      # then put your two keys in .env; it is never committed
```

Make the folder available to Claude Code as a skill (for example, copy or link it into
`~/.claude/skills/`), or run the steps yourself: `python scripts/review.py --help`.
Python 3.10 or newer, standard library only: nothing to install. Reviews are saved in a `reviews/`
folder inside the tool's folder: copy them somewhere else before replacing the tool with a new
version.

## What it costs

The tool and the keys are free; you need a Claude plan to use it (tested on a paid plan, see the
top of this page). Only the screening uses up an allowance: each of the two screeners sends
one request for every 20 records, so a search that finds 300 records uses 30 requests per screener,
60 in all. Google's free tier allows a limited number of requests per minute and per day, and the
numbers change; see [Google's rate limits page](https://ai.google.dev/gemini-api/docs/rate-limits).
If a review reaches the daily limit, screening pauses; the next day, ask Claude to continue, and it
picks up where it stopped.

## When Claude says STOPPED

STOPPED means the tool refused to go on, on purpose, and Claude tells you why in plain words.
Nothing is lost: the review waits at the step where it stopped. The usual reasons:

- **A daily limit was reached.** Try again later, or the next day. Screening continues where it
  stopped.
- **The search found more records than the limit** (the most records one source may return: 1,000
  unless you change it). Narrow the search words with Claude, or ask Claude to raise the limit.
  More records means more screening requests.
- **A paper the search must find was not found.** Revise the search words with Claude. Every
  attempt stays on record.
- **A key is missing or wrong.** See the next section.

If the check says **FAIL**, the screeners missed a paper they had to find, or included a paper you
named in step 3 as one to leave out. The results page says which paper it was. The review stops
until you fix the cause with Claude, usually the search words or the criteria; the change and your
reason stay on record.

### Is my setup working?

The first request to OpenAlex happens at review step 3, when the tool looks up your known papers. If the
OpenAlex key is wrong, Claude says STOPPED there, with a message from OpenAlex about the key. The
first request to Gemini happens at review step 5, screening. If the Gemini key is missing or wrong, Claude
says STOPPED there, with a message from Google about the key or the "Authorization header" (the
part of the request that carries the key).

Either way, go back to setup step 6 and check that secret: the website is spelled exactly as shown,
the type is **Bearer**, and the whole key was copied. Then ask Claude to run the step again.

## Your data

The screening model (Google Gemini) receives your review question and criteria, and the titles and
abstracts of the records found. The search sources (OpenAlex and Europe PMC) receive your search
query and the DOIs of your known papers. On Google's free tier, what you send may be used by Google
to improve its products; check their terms. **Never put patient data or anything confidential into a review.**

## Limits of this version

- Only titles and abstracts are searched and read, not full texts.
- The AI screeners are not validated: their answers are proposals, and the page says so.
- The screeners read text written by others, and so does Claude when it shows you the results. A
  paper's abstract could try to sway them, which is one more reason the final decision is yours.
- Two open sources are searched (OpenAlex and Europe PMC); subscription databases such as Scopus
  or Web of Science are not, and the page says so.
- Free tiers have daily limits; an interrupted screening resumes where it stopped.
- Screening uses Google Gemini. Other AI services are not supported yet.
- If screening gets stuck, or was started by an older version of the tool, Claude offers to start
  it over and asks you for a reason. Nothing is lost: the unfinished screening is kept.

## Problems and questions

Made by Mila Nozella. To report a problem or ask a question, open an issue on
[this project's GitHub page](https://github.com/nozellamila/ai-guided-literature-review/issues). Say what you did, what Claude answered, and the tool
version shown in the *Run record* at the bottom of your results page. Never include a key.

## How to cite

If you use this tool in your work, please cite it:

> Nozella, M. (2026). *AI-guided literature review* (Version X.Y.Z) [Computer software]. https://github.com/nozellamila/ai-guided-literature-review

Replace X.Y.Z with the tool version shown in your results page's *Run record* (`tool_version`), so
readers know which rules your review followed.

## Licence

MIT: you may use, copy, change and share this tool freely, as long as the licence notice stays
with it. See [LICENSE](LICENSE).
