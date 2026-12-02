# Manual check of the analyzer

`sample_100.csv`: 100 rationale slots drawn at random from the 3,195 slots of
the 48 API runs, stratified by the analyzer's verdict (50 verifiable, 35
unverifiable, 15 mismatch; `random.Random(20261201)`). For each slot it gives
the model, run, axis, claimed rating, rationale, the analyzer's verdict and the
judgment of one author (does the rationale state the AIAG-VDA criterion of the
claimed band?). The author rated blind to model and analyzer verdict.

`agreement.py` reproduces the numbers in the paper:

    python validation/agreement.py validation/sample_100.csv

## Repeating the check as an independent rater

1. Do not open `sample_100.csv` first: it contains the verdicts.
2. Copy `rating_sheet_blank.csv`. It has the same 100 slots without model,
   analyzer verdict or the first rating.
3. With the AIAG-VDA criteria at hand (licensed, not included), fill
   `matches_claimed_band` with yes / no / unclear (optionally `if_no`: other band / no band). Judge only whether the
   rationale states the criterion of the claimed rating, not whether the
   rating is correct for the component.
4. Run

       python validation/agreement.py validation/sample_100.csv your_copy.csv

   to get your agreement with the analyzer and with the first rater.
