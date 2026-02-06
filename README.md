# modal-judge

Simple Modal-based code judge API with HMAC request verification.

## What it does

- Exposes a FastAPI endpoint at `POST /execute`
- Verifies request signatures using:
  - `X-PyClimb-Timestamp`
  - `X-PyClimb-Signature`
- Runs submitted Python code in a network-blocked Modal sandbox
- Supports two modes:
  - `stdin`
  - `function`

## Requirements

- Python 3.10+
- Modal account and CLI configured

## Setup

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Create the Modal secret used by the app:

```bash
modal secret create pyclimb-judge JUDGE_TOKEN=your_shared_secret
```

3. Run locally with live reload:

```bash
modal serve modal_judge.py
```

4. Deploy:

```bash
modal deploy modal_judge.py
```

## Main file

- `modal_judge.py`
