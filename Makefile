# Reproducibility. The holdout scripts (08, 09) are run-once and deliberately NOT in `all`.
PY = python3 -I
.PHONY: all test dev report paper exploratory site live rollfix corrected
all: test dev report paper
test:
	for t in tests/test_*.py; do python3 $$t || exit 1; done
dev:
	$(PY) code/05_dev_premium.py
	$(PY) code/06_dev_calm_anxious.py
	$(PY) code/11_sensitivity_dev.py
	$(PY) code/12_dev_corrected.py
	$(PY) code/13_pooled_exploratory.py
exploratory:  # post-hoc robustness (reads holdout data; does not alter frozen outputs)
	$(PY) code/14_exploratory_robustness.py
	$(PY) code/15_macro_calendar.py
report:  # reads saved T08/T09 raw outputs only
	$(PY) code/10_report.py
	cp output/figures/*.pdf paper/figures/
paper:
	cd paper && latexmk -pdf -interaction=nonstopmode main.tex
site:  # project website (reads saved outputs; deployed by .github/workflows/pages.yml)
	$(PY) code/16_site.py
live:  # live record of meetings after the holdout (needs DATABENTO_API_KEY when a meeting is due); then rebuild the site
	$(PY) code/17_live_record.py
	$(PY) code/16_site.py
rollfix:  # re-price holdout windows that span a contract switch (docs/ROLL_ISSUE.md); needs DATABENTO_API_KEY
	$(PY) code/18_roll_fix.py
corrected:  # every holdout number on same-contract prices, from the saved prices (no key needed)
	$(PY) code/18_roll_fix.py --offline
	$(PY) code/19_corrected_robustness.py
