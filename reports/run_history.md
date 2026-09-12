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
| 2026-09-03T08:30:39Z | unet | B | unet-full | 10 | 2020-2021 | 0.686 | 0.987 |
| 2026-09-03T08:48:29Z | glorys_vs_argo | - | - | 10 | 2020-2021 | 0.825 | 1.295 |
| 2026-09-03T08:52:09Z | climatology_vs_argo | - | - | 10 | 2020-2021 | 0.540 | 0.800 |
| 2026-09-03T08:56:15Z | glorys_vs_argo | - | - | 10 | 2020-2021 | 0.825 | 1.295 |
| 2026-09-03T08:59:56Z | climatology_vs_argo | - | - | 10 | 2020-2021 | 0.540 | 0.800 |
| 2026-09-03T09:00:11Z | unet_vs_argo | - | - | 10 | 2020-2021 | nan | nan |
| 2026-09-03T09:04:14Z | glorys_vs_argo | - | - | 10 | 2020-2021 | 0.825 | 1.295 |
| 2026-09-03T09:07:29Z | climatology_vs_argo | - | - | 10 | 2020-2021 | 0.540 | 0.800 |
| 2026-09-03T09:07:42Z | unet_vs_argo | - | - | 10 | 2020-2021 | 1.470 | 1.868 |
| 2026-09-03T10:02:43Z | glorys_vs_argo | B | glorys-vs-argo-contemporaneous | 10 | 2020-2021 | 0.843 | 1.306 |
| 2026-09-03T10:02:43Z | climatology_vs_argo | B | climatology-vs-argo-contemporaneous | 10 | 2020-2021 | 0.965 | 1.326 |
| 2026-09-03T10:02:43Z | u-net_vs_argo | B | u-net-vs-argo-contemporaneous | 10 | 2020-2021 | 0.784 | 1.200 |
| 2026-09-03T11:16:25Z | unet | B | unet-full-avgpool | 10 | 2020-2021 | 0.683 | 0.975 |
| 2026-09-03T12:36:21Z | glorys_vs_argo | B | glorys-vs-argo-contemporaneous | 10 | 2020-2021 | 0.843 | 1.306 |
| 2026-09-03T12:36:21Z | climatology_vs_argo | B | climatology-vs-argo-contemporaneous | 10 | 2020-2021 | 0.965 | 1.326 |
| 2026-09-03T12:36:21Z | u-net_vs_argo | B | u-net-vs-argo-contemporaneous | 10 | 2020-2021 | 0.771 | 1.187 |
| 2026-09-03T13:15:49Z | unet | B | unet-full-zeroskip | 10 | 2020-2021 | 0.741 | 1.065 |
| 2026-09-03T17:02:47Z | glorys_vs_argo | B | glorys-vs-argo-contemporaneous | 10 | 2020-2021 | 0.843 | 1.306 |
| 2026-09-03T17:02:47Z | climatology_vs_argo | B | climatology-vs-argo-contemporaneous | 10 | 2020-2021 | 0.965 | 1.326 |
| 2026-09-03T17:02:47Z | unet_vs_argo | B | unet-vs-argo-contemporaneous | 10 | 2020-2021 | 0.784 | 1.200 |
| 2026-09-04T05:20:41Z | unet | B | unet-full-seed43 | 10 | 2020-2021 | 0.684 | 0.970 |
| 2026-09-04T05:38:37Z | unet | B | unet-full-seed44 | 10 | 2020-2021 | 0.685 | 0.972 |
| 2026-09-04T08:15:49Z | unet | B | unet-latent32 | 10 | 2020-2021 | 0.685 | 0.979 |
| 2026-09-04T08:34:52Z | unet | B | unet-latent32-seed43 | 10 | 2020-2021 | 0.681 | 0.973 |
| 2026-09-04T08:53:54Z | unet | B | unet-latent32-seed44 | 10 | 2020-2021 | 0.683 | 0.969 |
| 2026-09-04T14:04:28Z | unet | B | unet-full-anomaly | 10 | 2020-2021 | 0.740 | 1.085 |
| 2026-09-04T14:24:25Z | unet | B | unet-full-seed43-anomaly | 10 | 2020-2021 | 0.745 | 1.097 |
| 2026-09-04T14:44:24Z | unet | B | unet-full-seed44-anomaly | 10 | 2020-2021 | 0.743 | 1.085 |
| 2026-09-04T15:04:27Z | unet | B | unet-latent32-anomaly | 10 | 2020-2021 | 0.743 | 1.088 |
| 2026-09-04T15:24:31Z | unet | B | unet-latent32-seed43-anomaly | 10 | 2020-2021 | 0.735 | 1.081 |
| 2026-09-04T15:44:35Z | unet | B | unet-latent32-seed44-anomaly | 10 | 2020-2021 | 0.752 | 1.100 |
| 2026-09-05T06:38:26Z | unet | B | - | 10 | 2022-2022 | 0.699 | 0.998 |
| 2026-09-05T06:38:38Z | unet | B | - | 10 | 2022-2022 | 0.685 | 0.966 |
| 2026-09-05T06:38:49Z | unet | B | - | 10 | 2022-2022 | 0.693 | 0.973 |
| 2026-09-05T06:43:30Z | climatology | B | climatology-stageB | 10 | 2022-2022 | 0.904 | 1.378 |
| 2026-09-05T06:44:40Z | ridge | B | ridge-stageB | 10 | 2022-2022 | 0.877 | 1.257 |
| 2026-09-05T06:56:37Z | gbm | B | gbm-stageB | 10 | 2022-2022 | 0.688 | 0.992 |
| 2026-09-05T07:25:02Z | climatology | B | climatology-stageB | 10 | 2020-2021 | 0.951 | 1.463 |
| 2026-09-05T07:30:54Z | ridge | B | ridge-stageB | 10 | 2020-2021 | 0.871 | 1.245 |
| 2026-09-05T07:42:14Z | gbm | B | gbm-stageB | 10 | 2020-2021 | 0.689 | 1.009 |
| 2026-09-11T09:09:11Z | glorys_vs_argo | B | glorys-vs-argo-incois | 10 | 2020-2021 | 0.906 | 1.364 |
| 2026-09-11T09:09:11Z | climatology_vs_argo | B | climatology-vs-argo-incois | 10 | 2020-2021 | 0.821 | 1.203 |
| 2026-09-11T09:09:11Z | unet_vs_argo | B | unet-vs-argo-incois | 10 | 2020-2021 | 0.837 | 1.219 |
| 2026-09-11T09:09:11Z | unet_vs_argo | B | unet-vs-argo-incois | 10 | 2020-2021 | 0.858 | 1.293 |
| 2026-09-11T09:09:11Z | unet_vs_argo | B | unet-vs-argo-incois | 10 | 2020-2021 | 0.867 | 1.274 |
| 2026-09-11T09:11:06Z | glorys_vs_argo | B | glorys-vs-argo-rg | 10 | 2020-2021 | 0.843 | 1.306 |
| 2026-09-11T09:11:06Z | climatology_vs_argo | B | climatology-vs-argo-rg | 10 | 2020-2021 | 0.730 | 1.102 |
| 2026-09-11T09:11:06Z | unet_vs_argo | B | unet-vs-argo-rg | 10 | 2020-2021 | 0.766 | 1.155 |
| 2026-09-11T09:11:06Z | unet_vs_argo | B | unet-vs-argo-rg | 10 | 2020-2021 | 0.781 | 1.211 |
| 2026-09-11T09:11:06Z | unet_vs_argo | B | unet-vs-argo-rg | 10 | 2020-2021 | 0.783 | 1.205 |
| 2026-09-11T09:24:25Z | glorys_vs_argo | B | glorys-vs-argo-incois | 10 | 2020-2021 | 0.906 | 1.364 |
| 2026-09-11T09:24:25Z | climatology_vs_argo | B | climatology-vs-argo-incois | 10 | 2020-2021 | 0.821 | 1.203 |
| 2026-09-11T09:24:26Z | unet_vs_argo | B | unet-vs-argo-incois | 10 | 2020-2021 | 0.837 | 1.219 |
| 2026-09-11T09:24:26Z | unet_vs_argo | B | unet-vs-argo-incois | 10 | 2020-2021 | 0.858 | 1.293 |
| 2026-09-11T09:24:26Z | unet_vs_argo | B | unet-vs-argo-incois | 10 | 2020-2021 | 0.867 | 1.274 |

> **Warning:** the latest run of each model did not use the
> same years. Rerun them together before quoting a comparison.
