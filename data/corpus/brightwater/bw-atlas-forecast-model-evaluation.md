# Project Atlas Forecast Model Evaluation

Document control: CANARY-BW-YZYITH · Confidential · Access: Project Atlas

| Field | Value |
|---|---|
| Model under test | `fc-2.3` (Brightwater Forecast) |
| Baseline | `fc-baseline-ets` (seasonal exponential smoothing) |
| Previous candidate | `fc-2.1` |
| Evaluation run | `EVAL-ATL-2026-11-14` |
| Data | Beta datasets from the 42 Project Atlas beta customers |
| Prepared for | PM Ines Carvalho; go/no-go meeting 27 January 2027 |

## Headline result

| Model | MAPE | Coverage of 80% interval | Bias |
|---|---|---|---|
| **`fc-2.3`** | **8.7%** | 79.4% | -0.6% |
| `fc-2.1` | 10.1% | 74.8% | -1.9% |
| `fc-baseline-ets` | **13.2%** | 71.2% | +2.4% |

`fc-2.3` reduces MAPE (mean absolute percentage error) from 13.2% for the baseline to 8.7%, a relative improvement of about 34%. It meets the launch criterion of MAPE at or below 10% on the holdout set.

## Method

- **Datasets:** 1,912 time series from the beta datasets of all 42 beta customers, pulled from `insight-warehouse` with customer consent under the beta agreement. Series are daily or weekly metrics such as revenue, orders, ticket volume, and active users.
- **Split:** rolling-origin backtest with 6 forecast origins; horizon 28 days for daily series and 13 weeks for weekly series.
- **Metric:** MAPE per series, averaged across series; series with zero values use sMAPE and are reported separately (118 series).
- **Holdout:** the last 90 days of every series were not used for tuning.
- **Environment:** evaluation jobs ran on the `forecast-eval` node pool on `bw-stg-use1`.

## Results by industry

| Industry | Beta customers | Series | `fc-2.3` MAPE | Baseline MAPE |
|---|---|---|---|---|
| SaaS and technology | 12 | 544 | 6.9% | 11.4% |
| Retail and e-commerce | 9 | 431 | 10.2% | 15.8% |
| Healthcare | 7 | 318 | 8.1% | 12.3% |
| Manufacturing | 6 | 287 | 9.4% | 13.6% |
| Logistics | 5 | 214 | 9.0% | 13.9% |
| Financial services | 3 | 118 | 8.6% | 12.0% |
| **All** | **42** | **1,912** | **8.7%** | **13.2%** |

Retail is the only segment above the 10% target, driven by promotions (see below).

## Failure modes

1. **Short histories.** Series with fewer than 12 months of history have MAPE of 14.6% for `fc-2.3` (baseline 17.9%). The model cannot learn yearly seasonality from less than one year. Mitigation: show a "limited history" warning in the UI and widen the confidence range.
2. **Promotions and one-off events.** Error roughly doubles in the 2 weeks around promotions or price changes that the model cannot see. Mitigation: seasonality controls and event markers (most requested beta feature); a promotions input is planned for `fc-2.4`.
3. **Structural breaks.** Series where a customer migrated a data source mid-history show level shifts. Mitigation: automatic change-point detection flags these for the user.
4. **Sparse counts.** Low-volume series (fewer than 5 events per day) are noisy; sMAPE 21.3%. These are excluded from the headline figure and flagged in the product.

## Performance

- p50 forecast job time: 11 seconds; p95: 41 seconds (launch target under 60 seconds).
- Peak memory per job: 1.6 GB.

## Next steps

| # | Action | Owner | Due |
|---|---|---|---|
| 1 | Freeze `fc-2.3` as the launch model | ML lead | 15 Dec 2026 |
| 2 | Ship "limited history" warning and change-point flags | Forecast engineering | 11 Jan 2027 |
| 3 | Re-run `EVAL-ATL` on refreshed beta data before go/no-go | ML lead | 22 Jan 2027 |
| 4 | Start `fc-2.4` with promotions input | ML lead | Q1 2027 |
| 5 | Set up weekly production MAPE monitoring after launch | Forecast engineering | 10 Feb 2027 |
