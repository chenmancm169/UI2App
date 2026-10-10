# UI2App: Benchmarking Visual Interaction Inference in Executable Web Application Generation

[![Project Page](https://img.shields.io/badge/%F0%9F%8C%90%20Project_Page-UI2App-blue)](https://chenmancm169.github.io/UI2App-ProjectPage/)
[![Code](https://img.shields.io/badge/Code-UI2App-blue?logo=github)](https://github.com/chenmancm169/UI2App)
[![arXiv](https://img.shields.io/badge/arXiv-2607.06306-b31b1b)](https://arxiv.org/abs/2607.06306v2)
[![Dataset](https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-UI2App-yellow)](https://huggingface.co/datasets/UI2App/UI2App)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

**Generate executable web applications and infer their interactions from UI screenshots.**

## Overview

UI2App studies how vision-language models recover application structure and
interactive behavior from visual evidence. Each task provides a set of screenshots
from one application. The model generates a runnable web application that recreates
the interface and implements the interactions implied by the screenshots.

This repository provides the generation and evaluation pipeline for the
**95-application, 600-screenshot** benchmark, including automated interaction
inference evaluation and reference-based scoring.

## Highlights

- **Interaction inference from screenshots:** generate application behavior from visual cues without added behavioral descriptions.
- **Application-level generation:** 600 screenshots form 95 tasks spanning related pages and UI states.
- **IIS taxonomy:** seven interaction categories and three scope tiers evaluate functional correctness and state-management complexity.

## Evaluation

| Metric | What it measures |
| --- | --- |
| **EXEC** | Whether the production build succeeds and the home page renders meaningful content. |
| **VFS** | Visual fidelity after route matching, using size, text, position and color comparisons. |
| **IIS** | Interaction inference evaluated using the IIS taxonomy. |

## Setup

Python 3.10+, Node.js/npm, pnpm, Chromium and Tesseract are required on Linux or macOS.

```sh
pip install -r requirements.txt
playwright install chromium
cp .env.example .env
```

Generation uses an OpenAI-compatible Chat Completions interface. Set
`OPENAI_API_KEY` and, when required, `OPENAI_BASE_URL` in `.env`, and pass the
provider's model ID through `--model`. Adapters for other model APIs and
provider-specific options can be added in `benchmark/support/llm.py`.
Install Tesseract using your operating system's package manager.
For IIS, install the [Codex CLI](https://developers.openai.com/codex/cli/)
and sign in. The default judge is `gpt-6-luna` with medium reasoning effort.

## Prepare the dataset

Download the dataset from Hugging Face:

```sh
python -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='UI2App/UI2App', repo_type='dataset', local_dir='../UI2App-dataset')"
```

Import its screenshots and reference annotations (or use an existing local copy):

```sh
python data/sync_dataset.py --source ../UI2App-dataset
```

Download the reference application sources for visual evaluation:

```sh
python data/download_sources.py --dataset ../UI2App-dataset
```

The scripts prepare screenshots in `data/apps/`, reference annotations in
`data/annotations/` and reference sources in `data/sources/`.

## Generate and evaluate

```sh
python benchmark/pipeline.py --project 01_fashion-ecommerce --model MODEL_NAME
python benchmark/run_all.py --model MODEL_NAME --concurrency 5
```

The pipeline plans, generates and debugs the application, then evaluates EXEC,
VFS and IIS. Each run saves generated code, evaluation screenshots and scores
in `data/runs/`.

Automated IIS evaluation uses Codex CLI to assess generated source code and
rendered screenshots with the IIS taxonomy. Use `--skip-iis` to run EXEC/VFS alone.
Run either entry point with `--help` for model, generation and evaluation options.

## Evaluate existing runs

Recompute visual evaluation and IIS for an existing run:

```sh
python benchmark/pipeline.py --project 01_fashion-ecommerce --model MODEL_NAME \
  --skip-gen --run-dir /path/to/your/run
```

Run only IIS after visual evaluation has produced `eval_screenshots/`:

```sh
python iis/evaluate.py --run-dir /path/to/your/run \
  --reference data/annotations/rii.jsonl
```

Scores are saved in `result.json`; `iis.json` contains the IIS category judgments.

## Code structure

- `benchmark/pipeline.py`: single-application generation and evaluation.
- `benchmark/run_all.py`: concurrent batch scheduling and aggregation.
- `benchmark/stages/`: generation, route matching and visual scoring.
- `benchmark/prompts.py`: all planning, generation and repair prompts.
- `iis/`: automated IIS evaluation, scoring and independent prompts.
- `data/`: dataset import and reference source download scripts.

## License

Code is licensed under [MIT](LICENSE). The [dataset](https://huggingface.co/datasets/UI2App/UI2App)
and reference annotations are distributed under CC BY 4.0.

## Citation

If you use UI2App in your research, please cite:

```bibtex
@article{chen2026ui2app,
  title = {UI2App: Benchmarking Visual Interaction Inference in Executable Web Application Generation},
  author = {Chen, Grace Man and Guo, Litao and Wu, Yifan and Chen, Yiyu and Tseng, Yenchi and Liu, Sicheng and Luo, Yuyu and Chen, Ying-Cong},
  journal = {arXiv preprint arXiv:2607.06306},
  year = {2026},
  eprint = {2607.06306},
  archivePrefix = {arXiv},
  primaryClass = {cs.SE}
}
```
