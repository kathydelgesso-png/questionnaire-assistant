# questionnaire-assistant

Security questionnaires take a lot of time from a GRC team. Customers ask many of the same questions, and the answers usually already sit in policies the team maintains. This tool drafts a first answer from those policies so a person can review it instead of starting from a blank page.

## How it works

1. Each question is scored against the sections of the policy files with TF-IDF. Words that show up in fewer sections count more. There is no vector database.
2. Only the closest sections are sent to Claude, with instructions to use that text and nothing else. The draft is 1 to 3 sentences, plus a citation (policy file and section heading) and a confidence of high, medium, or low.
3. If no section is close enough, the model is not called. The answer says the policy library does not cover the question, and confidence is low.
4. Results are written to `out/answers.csv`. `needs_review` is `true` when confidence is not high. A person reviews those rows, and the others, before anything is sent to a customer.

## Quickstart

Python 3.11 or newer. From this directory:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

You can also run `python -m qa_assistant` from this directory without installing.

The API key is taken from the environment variable `ANTHROPIC_API_KEY`. The tool does not read a key from a file, and it does not write the key to the output or the log.

```bash
export ANTHROPIC_API_KEY="your key"
python -m qa_assistant answer \
  --questionnaire samples/questionnaire.csv \
  --policies policies/ \
  --out out/answers.csv
```

The default model is `claude-sonnet-4-5`. Pass `--model` with an id your account can call if the API rejects that default.

`out/` and `.env` are listed in `.gitignore`.

## Mock example

`--mock` writes the same CSV without calling the API and without a key. It copies the first sentence of each matched section, so the text stays inside the retrieved policy. The same input always produces the same file.

```bash
python -m qa_assistant answer \
  --questionnaire samples/questionnaire.csv \
  --policies policies/ \
  --out out/answers.csv \
  --mock
```

That command prints:

```text
Total questions: 13
Need review: 2
```

The CSV columns are `id`, `question`, `answer`, `citations`, `confidence`, and `needs_review`. Two rows from this run:

```csv
id,question,answer,citations,confidence,needs_review
AC-1,Do employees need multi-factor authentication to access production systems?,Employees use multi-factor authentication to access production systems.,access-control.md: Multi-factor authentication,high,false
GAP-1,Do you hold a current SOC 2 Type II or ISO 27001 certification?,The policy library does not cover this question.,,low,true
```

The sample library is five short policies for a fictional company, ExampleCo: access control, encryption, incident response, vendor management, and backup and recovery. The sample questionnaire includes two questions those policies do not cover (a SOC 2 or ISO 27001 certification, and a public bug bounty). Both come back with low confidence and `needs_review` set to `true`.

On a real run, Claude writes the 1 to 3 sentences. The mock does not.

## Design

The model only drafts. It sees the retrieved sections, not the rest of the library, and it is told not to guess when those sections do not answer the question. A GRC engineer checks the draft against the cited section and decides what to send. The tool does not submit answers.

## Demo (real run)

TODO: real run output to be added

## Tests

```bash
pip install -e ".[dev]"
pytest
```

GitHub Actions runs those tests on push and on pull request. The workflow does not use secrets.
