# Run history

Every scored run, oldest first. The years are recorded because runs
made before and after a year finished ingesting are **not** comparable,
however similar the numbers look.

The **variant** column matters as much as the model name: three runs
recorded as `unet` can differ in their bottleneck, and without it they
are indistinguishable here.

| Recorded (UTC) | Model | Stage | Variant | Train yrs | Eval | Below-surf RMSE | Thermocline RMSE |
|---|---|---|---|---:|---|---:|---:|
| 2026-08-29T07:22:00Z | climatology | - | - | 4 | 2020-2021 | 1.042 | 1.590 |
| 2026-08-29T07:22:39Z | ridge | - | - | 4 | 2020-2021 | 0.838 | 1.265 |
| 2026-08-29T07:26:02Z | gbm | - | - | 4 | 2020-2021 | 0.637 | 0.984 |
| 2026-08-29T08:54:01Z | climatology | - | - | 5 | 2020-2021 | 1.019 | 1.550 |
| 2026-08-29T08:55:04Z | ridge | - | - | 5 | 2020-2021 | 0.834 | 1.258 |
| 2026-08-29T08:59:54Z | gbm | - | - | 5 | 2020-2021 | 0.626 | 0.964 |
| 2026-08-29T12:06:19Z | climatology | - | - | 8 | 2020-2021 | 0.969 | 1.480 |
| 2026-08-29T12:07:12Z | ridge | - | - | 8 | 2020-2021 | 0.831 | 1.255 |
| 2026-08-29T12:12:39Z | gbm | - | - | 8 | 2020-2021 | 0.613 | 0.942 |
| 2026-08-29T15:32:03Z | climatology | - | - | 10 | 2020-2021 | 0.962 | 1.473 |
| 2026-08-29T15:33:26Z | ridge | - | - | 10 | 2020-2021 | 0.829 | 1.252 |
| 2026-08-29T15:40:01Z | gbm | - | - | 10 | 2020-2021 | 0.606 | 0.933 |
| 2026-09-01T09:55:30Z | unet | A | - | 10 | 2020-2021 | 0.599 | 0.896 |
| 2026-09-02T12:37:04Z | climatology | - | - | 10 | 2020-2021 | 0.951 | 1.463 |
| 2026-09-02T12:38:17Z | ridge | - | - | 10 | 2020-2021 | 0.819 | 1.240 |
| 2026-09-02T12:49:49Z | gbm | - | - | 10 | 2020-2021 | 0.592 | 0.916 |
| 2026-09-02T14:41:24Z | unet | A | - | 10 | 2020-2021 | 0.589 | 0.884 |
| 2026-09-02T17:21:16Z | unet | A | unet-latent32 | 10 | 2020-2021 | 0.593 | 0.888 |
| 2026-09-02T18:08:13Z | unet | A | unet-latent32-noskip | 10 | 2020-2021 | 0.709 | 1.049 |
| 2026-09-03T00:50:01Z | unet | B | unet-full | 10 | 2020-2021 | 0.688 | 0.988 |
| 2026-09-03T00:59:03Z | ridge | - | - | 10 | 2020-2021 | 0.871 | 1.245 |
| 2026-09-03T01:13:48Z | ridge | B | ridge-stageB | 10 | 2020-2021 | 0.871 | 1.245 |
| 2026-09-03T01:48:40Z | gbm | B | gbm-stageB | 10 | 2020-2021 | 0.689 | 1.009 |
| 2026-09-03T01:52:52Z | climatology | - | - | 10 | 2020-2021 | 0.951 | 1.463 |
| 2026-09-03T01:57:42Z | climatology | B | climatology-stageB | 10 | 2020-2021 | 0.951 | 1.463 |
| 2026-09-03T07:52:33Z | unet | B | unet-full | 10 | 2020-2021 | 0.688 | 0.976 |
