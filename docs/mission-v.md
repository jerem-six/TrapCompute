# Mission V — one-hour endurance and DC input power

On December 13, 2026, TrapI4 sustained **52.006 FPS across four RTSP/TCP test streams for 3,600 seconds**, delivering **187,220 detection records**. The Orange Pi 4 Pro ran native V35 at the stock **852 MHz** NPU clock. Active airflow held the highest recorded board sensor reading to **58.3 °C**. The monitored DC input averaged **4.850 W**, totaling **4.850 Wh** for the measured hour.

| Feed | Delivered | Delivered FPS | Latency P50 / P99 |
| --- | ---: | ---: | ---: |
| 1 | 46,806 | 13.002 | 50.2 / 114.9 ms |
| 2 | 46,805 | 13.001 | 52.9 / 117.5 ms |
| 3 | 46,805 | 13.001 | 44.3 / 111.2 ms |
| 4 | 46,804 | 13.001 | 50.3 / 114.0 ms |

All four feeds had zero backend drops, reconnects, and ingress gaps over 500 ms. The 640 × 640 H.264 feeds used independently paced test media. The workstation encoded and published the inputs and collected the results. TrapI4 decoded the streams and performed all inference with one resident model. Camera capture and model accuracy evaluation were outside the run.

## Passive Pass comparison

The passive attempt returned **31,477 detections** before the benchmark guard stopped it after **605.04 seconds**. Its highest saved reading was **81.833 °C**. The guard checks both clock and temperature. The reading that triggered it was not recorded.

The comparison uses board seconds 10 through 600 of each run, with the same publisher inputs and configuration. Latency runs from picture arrival at the board’s RTSP adapter to detection completion. Percentiles pool all four feeds using nearest rank.

| Metric | Passive Pass | Cooled | Cooled minus passive |
| --- | ---: | ---: | ---: |
| P19 latency | 40.55 ms | 39.87 ms | −0.68 ms |
| P95 latency | 62.28 ms | 66.96 ms | +4.68 ms |
| P99 latency | 100.91 ms | 374.52 ms | +273.61 ms |
| Average DC input | 4.791 W | 4.814 W | +0.023 W |

All 494 cooled results above 250 ms in the matched window completed before the one-minute mark. In the last 590 seconds of the cooled run, P95 was **63.67 ms** and P99 was **138.55 ms**.

## How power was measured

An ESP32-S3 and INA219 recorded about one DC input sample per second. The cooled hour contained 3,601 samples. Two clock exchanges mapped the board’s measurement boundaries to the workstation’s monotonic clock. Energy uses trapezoidal integration over the exact 3,600-second board window after ten seconds of warm-up. The Passive Pass guard stop left only the pre-run clock anchor, so the passive matched power value is approximate.

The numbers describe the monitored DC input path. The setup did not measure cooler power independently or establish AC wall power. The observed 0.023 W difference is too small to assign to cooling. The included numeric evidence summarizes the runs. Raw captures remain local.

[Sanitized numeric evidence](mission-v-evidence.json)
