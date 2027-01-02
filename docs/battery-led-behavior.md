# Battery and status LED behavior for the main Dialer

Future Dialer requirement; do not add this behavior to the standalone sleep test.

## Factory battery measurement reference

- SenseCAP Watcher factory BSP reads battery voltage on ESP32-S3 ADC1 channel 2 (GPIO3).
- The divider is enabled through TCA9555 P15 (`BSP_PWR_BAT_ADC`).
- ESP-IDF curve-fitting ADC calibration converts raw counts to millivolts; the BSP then scales by `82 / 20` (4.1) to estimate battery voltage.
- Battery percentage is based on the mean of 10 voltage samples and the BSP polynomial `(-V^2 + 9016*V - 19189000) / 10000`, with V in mV and output clamped to 0–100%.
- This is the factory firmware's voltage-based estimate, not a per-device calibrated fuel gauge; load and cell voltage relaxation can affect the reported percentage.

## Dialer V2 status LED behavior

- Startup confirmation: green for 1 second.
- LED brightness is 25% (about 30% lower than the prior 35% setting).
- On battery at 25% or lower, pulse red; while charging at 0–25%, show steady red.
- While charging at 26–94%, keep the LED off; at 95% or higher, show green.
- When a deep-sleep wake occurs at the final power-off deadline, show blue for 3 seconds, then drop the system-power hold.
- Scheduled final shutdown uses the ESP32 RTC timer only; GPIO2 is not configured as a deep-sleep wake source because its asserted-low interrupt held the unit awake instead of entering deep sleep.
