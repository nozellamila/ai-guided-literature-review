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

## Why not just ask a chatbot for papers?

A chat model writes the most likely continuation of what you typed. Ask it for papers supporting
an idea and it tends to agree with you, and it can produce references that look real and are not.
This tool keeps the useful part, an AI reading hundreds of abstracts quickly, and puts around it
the habits of a careful review: criteria fixed before searching, a real database search anyone can
repeat, two independent screeners, a check of every quote, and the decisions left to you.
The rules it follows, and how each is enforced, are in [RULES.md](RULES.md).

## The eight steps

| Step | What you do | Why it exists |
|---|---|---|
| 1. Question | Write your question in one sentence | A review answers one question, decided before looking |
| 2. Criteria | Say what makes a paper relevant, what excludes it, and what would count *against* your idea | So the results cannot reshape what counts; a review that only looks for support finds support |
| 3. Known papers | Give at least one paper the search must find | Proves the search reaches the right literature |
| 4. Search | Agree the search words with Claude | The exact query is saved and run in titles and abstracts on every source, so anyone can repeat it |
| 5. Screen | Wait a few minutes | Two AI screeners read every abstract independently |
| 6. Check | Read the result | The tool checks the screeners: every quote, and the known papers |
| 7. Results | Open the page and the sheet | Every record, disagreements first, nothing summarised away |
| 8. Decisions | Decide each candidate, with a reason | The AI proposes; you decide |

## What you need

- A Claude account. Tested on a paid plan; the free plan has not been tested yet.
- A free Google Gemini API key (for the screening model).
- A free OpenAlex API key (for the search).
- About 15 minutes for the setup, once.

An API key is like a password that lets a program use a service on your behalf. Keep yours
private, and **never paste a key into a chat**: the setup below gives it to the tool without the
chat ever seeing it.

## Setup in the Claude app (no programming needed)

1. **Get a Gemini key.** Go to <https://aistudio.google.com/apikey>, sign in with a Google
   account, click *Create API key*, and copy it somewhere private.
2. **Get an OpenAlex key.** Create a free account at <https://openalex.org>, then open your
   account's API settings and copy the key.
3. **Download the tool.** Get the file `ai-guided-literature-review.zip` from this project's
   *Releases* page (or from the person who shared it with you). Do not unzip it.
4. **Turn on files.** In Claude, open *Settings > Capabilities* and turn on
   *Create and edit files*.
5. **Allow the three websites the tool uses.** On the same page, in the network settings, allow:
   `api.openalex.org`, `www.ebi.ac.uk`, `generativelanguage.googleapis.com`.
6. **Give the tool your keys, safely.** In the desktop app, open the settings of the *Default*
   environment and go to *Network secrets*. Add two secrets, both of type **Bearer**:
   - host `generativelanguage.googleapis.com`, value: your Gemini key;
   - host `api.openalex.org`, value: your OpenAlex key.

   The preview should read `Authorization: Bearer ***`. The app then adds the key to the tool's
   requests on the way out; neither the chat nor the tool ever sees it.
   Do **not** use the *Environment variables* section for keys: anyone using the environment can
   see those values.
7. **Install the tool.** Open *Customize > Skills*, click **+**, then *Create skill*, then
   *Upload a skill*, and choose the zip file. Check that it is switched on.
8. **Start.** Open a new chat. In the desktop app, choose the **Default** environment (not
   *Auto*). Type: *"I want to start a literature review."*

**One review lives in one chat.** Each new chat starts empty, so to continue a review another day,
reopen the same chat. At the end of each step, download the review folder as your own copy.

What has been tested: the steps above on the Claude desktop app, *Default* environment, paid plan,
November 2026; on the web app, the allowed websites. Not yet tested: network secrets on the web app,
and the free plan.

## Setup in Claude Code (for people comfortable with a terminal)

```bash
git clone <this repository>
cd ai-guided-literature-review
cp .env.example .env      # then put your two keys in .env; it is never committed
```

Make the folder available to Claude Code as a skill (for example, copy or link it into
`~/.claude/skills/`), or run the steps yourself: `python scripts/review.py --help`.
Python 3.10 or newer, standard library only: nothing to install.

## Your data

Only bibliographic records (titles and abstracts from public databases) are sent to the screening
model. On Google's free tier, what you send may be used by Google to improve its products; check
their terms. **Never put patient data or anything confidential into a review.**

## Limits of this version

- Only titles and abstracts are searched and read, not full texts.
- The AI screeners are not validated: their answers are proposals, and the page says so.
- Two open sources are searched (OpenAlex and Europe PMC); subscription databases such as Scopus
  or Web of Science are not, and the page says so.
- Free tiers have daily limits; an interrupted screening resumes where it stopped.
- The screening model must be one whose service is known to enforce the reply format. Today that
  is Google Gemini; the tool refuses other services.
- If a screening cannot finish (one batch refused every time), it is started over, both screeners,
  with a reason (`restart-screen`). The unfinished screening is kept, not deleted. A screening
  started by an earlier version of the tool is also started over, so both halves follow the same
  procedure.
