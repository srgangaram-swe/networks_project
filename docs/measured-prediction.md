# Prediction with incomplete latency observations

This post hoc study uses the 70 completed home Wi-Fi trials from November 28.
It keeps the original analysis and observations unchanged. The unit of prediction
is a ten-second trial, with seven conditions repeated in ten recorded blocks.

The analysis specification fixes three observable targets before fitting:

- On-time p99: the nearest-rank 99th percentile among replies within one second.
- Deadline-capped p99: the nearest-rank percentile of min(response time, 1000 ms)
  among sent requests. A missed deadline contributes the known capped value of
  1000 ms. This defines a bounded outcome; it does not assume the missing reply
  actually arrived at 1000 ms. Unsent slots are excluded from both RTT targets.
- Deadline-miss percentage: 100 times missed deadlines divided by sent requests.

Only requested aggregate rate and flow count enter the prediction models.
Same-trial RTT, goodput, jitter, send lag and deadline outcomes are excluded from
the predictors. Those quantities would be unavailable before the trial and
could leak the answer. Block number is a split identifier, not a predictor.

Ridge and Lasso use the existing four penalties, 0.01, 0.1, 1 and 10. We hold
out one complete block at a time. Within each training set, three grouped folds
select the penalty by mean absolute error. Scaling is fitted inside those folds.
Predictions are clipped to each target's physical bounds. Comparisons include
the training-wide mean and the mean for the same condition in training blocks.
The condition mean is a stronger baseline than the overall mean.

We also repeat validation without block 10, which spans the client restart,
and fit blocks 1 through 5 to predict blocks 6 through 10. The latter check
uses only earlier trials for training. All three evaluations and both models
are retained regardless of their performance. The chronological split was
chosen after collection, so it is not a prospective test on a new session.

We report MAE and RMSE for every model and target. Exploratory intervals use
2,000 paired bootstrap draws of whole-block mean absolute-error differences
against the condition mean. They condition on the fitted predictions and do
not account for post hoc target selection or multiple comparisons. Overlapping
training folds and only ten blocks further limit precision.

The full latency tail above one second cannot be recovered from these records
without assumptions about missing responses. More packets from the same short
trials do not create more independent replications. These results evaluate
within-session prediction at previously observed settings, not a causal load
effect, a new household, an unseen load or a guarantee for another day.

## Reproduce

From the repository root, with the pinned analysis dependencies installed:

    .venv/bin/python -m analysis.observed_report \
      data/reference/mac-wifi-2026-11-28 \
      --output .local/measured-prediction-rebuild

Use an unused destination. The command checks published input hashes, verifies
all 350,000 request rows against the run summaries, and retains every held-out
prediction, split, error table and figure. It writes a manifest for its outputs.
Original raw records and the earlier unavailable paired-tail fits stay intact.

Methods follow the separation of model selection and evaluation discussed by
[Cawley and Talbot](https://jmlr.org/papers/v11/cawley10a.html) and use
[scikit-learn](https://jmlr.org/papers/v12/pedregosa11a.html). The
[survival-analysis introduction](https://scikit-survival.readthedocs.io/en/stable/user_guide/00-introduction.html)
explains the distinction between an observed event time and a censoring bound.
We do not fit or claim validation of a survival model beyond the recorded deadline.

## Measured result

The [published result](../data/reference/mac-wifi-prediction-2026-11-29/README.md)
retains all 70 trials. On-time p99 MAE is 48.34 ms for the condition mean,
58.75 ms for Ridge and 58.88 ms for Lasso. Both linear models beat the global
mean but lose to the condition mean for all three targets. Chronological and
nine-block checks retain that ordering. Some exploratory error-difference
intervals cross zero when the restart block is removed. The data supports
within-session comparisons, not a validated full-tail predictor.
