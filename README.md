# LLM-generated DFMEA: data and analysis code

Data and code for the paper on how six general-purpose LLMs perform a Design
FMEA of the MCP2551 CAN transceiver of an ADAS radar sensor.

## Contents

```
prompt/prompt_template.txt   the elicitation prompt; the datasheet text is replaced by a placeholder
config/models.yaml           the six models, API identifiers and settings
lab/providers.py             API adapters (standard library only)
lab/runner.py                sends the prompt N times per model and stores each run
lab/score.py                 runs the analyzer on a table; verifiable rate
lab/rescore.py               Boundary and NC-D checks
pipeline/                    the analyzer (parsing, AP, rationale matching, datasheet grounding)
fixtures/                    seven fixed outputs and expected results (regression test)
v3_datasheet/<model>/        API runs: fable, opus, gpt, grok, gemini31 (8 each)
v6_api/dsflash/              API runs: DeepSeek V4.1-Flash (8)
v6_chat/<model>/             web-interface runs used for validation: opus, gemini31, dsflash (8 each)
analysis/                    scripts and JSON outputs behind every table and figure in the paper
validation/                  manual check of the analyzer: 100 sampled slots, human labels, agreement script
```

Each API run is a pair `run_NNN.md` (the model's table) and `run_NNN.meta.json`
(requested and reported model identifier, settings, timestamp, token usage,
stop reason). Web-interface runs have no metadata, because the interface does
not report it.

## Not included

- **AIAG-VDA handbook content.** The AP table and the Severity, Occurrence and
  Detection criteria are licensed and are not redistributed. The analyzer
  imports them from four files that you must create from your own copy of the
  handbook: `pipeline/ap_table.py`, `pipeline/severity_table.py`,
  `pipeline/occurrence_table.py` and `pipeline/detection_table.py`. Without
  them, the analyzer does not run.
- **The MCP2551 datasheet text.** It is public (Microchip DS21667); paste it
  between the markers in `prompt/prompt_template.txt`.

## Reproducing the results

With the four table files in place:

```bash
pip install -r requirements.txt
python -m lab.score --regress                              # must pass on all 7 fixtures
python analysis/sixmodels.py . analysis/six.json           # per-run metrics, Kruskal-Wallis, CI
python analysis/models_vs.py . analysis/models_vs.json     # web interface vs API, pairwise tests
python analysis/overlap.py . analysis/overlap.json         # failure-cause overlap
python analysis/web_vs_api.py . analysis/web_vs_api.json   # web vs API, 14 metrics x 3 models (42 tests)
python validation/agreement.py validation/sample_100.csv   # analyzer vs human (83/100, kappa 0.66)
cd analysis
python pairs.py                                            # pairwise table
python tables.py                                           # LaTeX tables
python figs.py six.json figures                            # figures
python fig_vr_colored_h.py six.json figures
python fig_ncd_colored.py six.json figures
```

The JSON files in `analysis/` are the outputs used in the paper. The
bootstrap uses a fixed seed, so the confidence intervals are reproduced
exactly.

To make new runs, copy `.env.example` to `.env`, add your API keys, and use
`python -m lab.runner` (see the usage at the top of `lab/runner.py`).
