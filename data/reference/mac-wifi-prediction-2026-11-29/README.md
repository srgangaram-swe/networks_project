# Prediction from the 70 measured Wi-Fi trials

This post hoc analysis uses the complete November 28 home Wi-Fi campaign:
70 trials, ten blocks, seven conditions and 350,000 scheduled request slots.
It preserves the original measured export and its unavailable paired-tail
regression. No trial was discarded or recollected for this analysis.

The input is [the approved Wi-Fi reference](../mac-wifi-2026-11-28/README.md).
Collector source c2247fad73d1b385c21dc541f642eaf93ef35e5a is recorded in the
run table. report.json identifies every input hash, analysis module hash,
library version and held-out split. manifest.json hashes the generated results.
The method and rebuild command are in [the prediction guide](../../../docs/measured-prediction.md).

## Findings

Only requested Mb/s and flow count enter the models. Each trial is predicted
with its entire block outside training. Three inner grouped folds select the
Ridge or Lasso penalty. The condition mean uses only training trials at the
same requested rate and flow count.

| Target | Global mean MAE | Condition mean MAE | Ridge MAE | Lasso MAE |
|---|---:|---:|---:|---:|
| On-time p99, ms | 73.97 | 48.34 | 58.75 | 58.88 |
| Deadline-capped p99, ms | 431.92 | 215.79 | 234.10 | 234.08 |
| Deadline misses, percentage points | 1.68 | 0.79 | 1.03 | 1.05 |

Both linear models improve on the global average, but neither beats the
condition mean. Training only on the first five blocks and predicting the last
five retains that result. Removing the restart block also retains the MAE
ordering, although some exploratory error-difference intervals cross zero.
These results do not establish a useful deployed tail predictor.

The capped target defines min(response time, 1000 ms) for sent requests. A
missed deadline therefore has a known capped cost, while its actual response
time remains unknown. Forty capped p99 values equal 1000 ms. Unsent slots have
no RTT and remain in separate accounting. The full tail beyond one second
cannot be identified from these records without additional assumptions.

## Files and figures

- targets.csv retains the design, original run metrics and all three observable targets.
- all_blocks-predictions.csv contains 840 predictions: 70 trials, three targets
  and four predictors. all_blocks-metrics.csv gives MAE, RMSE and exploratory
  paired block-bootstrap error differences against the condition mean.
- uninterrupted files repeat the analysis on 63 trials in blocks 1 through 9.
- chronological files fit blocks 1 through 5 and predict the 35 trials in blocks
  6 through 10. These are later observations in the same session, not a new day.
- Each figure is available as a vector PDF and a PNG. Values are never adjusted
  to improve visual separation. The report uses larger layouts for page reading.

![Errors for the measured trial targets](prediction-errors.png)

![Every held-out on-time and capped-tail prediction](measured-predictions.png)

![All 70 observed trial outcomes](all-trial-targets.png)

All models and targets were selected after collection. The uncertainty analysis
uses ten blocks, conditions on fitted predictions and has no multiple-comparison
adjustment. The results describe this household session at known settings.
They do not identify a causal load effect or validate another network.
