# SenseCAP Watcher factory audio reference

Collected from the Seeed factory firmware BSP for later comparison with Dialer settings. These are firmware configuration values, not a recommendation to copy them unchanged.

## Shared I2S setup

- I2S peripheral: port 0, master role, full duplex TX/RX.
- Default sample rate: 16 kHz (`DRV_AUDIO_SAMPLE_RATE`).
- Default word width: 16-bit; mono slot mode (`BSP_I2S_DUPLEX_MONO_CFG`).
- TX and RX channels use DMA; `auto_clear` is enabled and interrupt priority is 4.
- Pin mapping: MCLK GPIO10, BCLK/SCLK GPIO11, WS/LRCK GPIO12, serial data to codec GPIO15 (`DSIN`), serial data from codec GPIO16 (`DOUT`).
- RX is initialized using the right I2S slot in `bsp_audio_init`. In `bsp_codec_set_fs`, the capture device is opened with `channel=2` and channel mask 1; check the exact ESP codec API semantics before translating this into ESPHome.

## Microphone input

- BSP uses an ES7243-family ADC codec: probes ES7243 first, then falls back to ES7243E.
- `bsp_codec_set_fs` applies `DRV_AUDIO_MIC_GAIN = 27.0` through `esp_codec_dev_set_in_gain` when reopening the capture codec.
- Microphone path is I2S RX; the ES8311 speaker codec is separate.
- `bsp_i2s_read` has an optional compile-time sample left shift when `CONFIG_BSP_AUDIO_MIC_VALUE_GAIN > 0`. The exact Kconfig value has not been established here.

## Speaker output and amplifier

- DAC codec: ES8311, configured for DAC/output mode, I2C control, external MCLK enabled, codec is not I2S master, and `digital_mic=false`.
- BSP hardware-gain metadata: PA voltage 5.0 V, codec DAC voltage 3.3 V.
- `pa_pin` is `GPIO_NUM_NC`; the amplifier is not enabled by this codec GPIO. The Watcher board controls its PA rail separately through the IO expander (`BSP_PWR_CODEC_PA`, TCA9555 P12).
- `bsp_codec_volume_set` clamps requested output volume to 0–95%; the factory code comments that the 95% cap avoids distortion.
- Output samples are sent through I2S TX; `bsp_i2s_write` serializes codec access with a mutex.

## Notes for a fair comparison

- The 27.0 microphone gain is passed as codec input gain, not a universal digital dB multiplier. Compare the ESPHome/API gain semantics and whether additional DSP gain is enabled.
- 95% is a software output-volume ceiling, not a measured acoustic loudness target. The 5.0 V / 3.3 V values are hardware-gain metadata used by the codec driver.
- Exact PA amplifier IC, board-level analog gain network, actual I2S runtime format for each application, and `CONFIG_BSP_AUDIO_MIC_VALUE_GAIN` remain to be verified against the relevant schematic/datasheet and app configuration.

## Dialer V1 comparison/update

The Dialer V1 native Watcher voice package was updated to match the factory values where compatible:

- Microphone gain changed from 24 dB to 27 dB.
- Sample rate, 16-bit format, I2S pins, ES8311 speaker DAC and ES7243E microphone ADC already matched the factory path.
- `volume_max: 95%` remaps the Speaker Media Player's logical 0–100% control to a 0–95% codec-output range. This preserves the confirmed 100% user-facing startup volume while applying the factory BSP's 95% distortion-avoidance ceiling. Announcement volume uses the same player remapping.
- The BSP's `pa_voltage: 5.0` and `codec_dac_voltage: 3.3` are driver hardware-gain metadata; they are not directly represented by the current ESPHome ES8311 configuration. PA rail enable remains the separate TCA9555 P12 switch.

## Source

- [Seeed factory BSP source: `sensecap-watcher.c`](https://github.com/Seeed-Studio/SenseCAP-Watcher-Firmware/blob/main/components/sensecap-watcher/sensecap-watcher.c)
- [Seeed factory BSP header: `sensecap-watcher.h`](https://github.com/Seeed-Studio/SenseCAP-Watcher-Firmware/blob/main/components/sensecap-watcher/include/sensecap-watcher.h)
