# Greenhouse controller wiring reference

This is the wiring plan for the reconstructed ESP32 prototype. Open [wiring.drawio](wiring.drawio) in diagrams.net to edit the diagram. The original Altium project was unavailable. The table and [connection CSV](connections.csv) describe the proposed circuit for drafting a schematic or building a low-voltage bench prototype.

| Signal | ESP32 Dev Module | Connection |
| --- | --- | --- |
| Air sensor data | GPIO21 | SHT20 SDA |
| Air sensor clock | GPIO22 | SHT20 SCL |
| Soil reading | GPIO34 (ADC1 input) | Capacitive probe analog output |
| Alarm | GPIO25 | Active-high LED with series resistor or a compatible buzzer driver |
| Pump command | GPIO26 | Active-high logic input on the pump driver |
| Fan command | GPIO27 | Active-high logic input on the fan driver |
| Sensor supply | 3V3 | SHT20 and 3.3 V-compatible soil probe |
| Logic return | GND | Sensors and non-isolated driver logic grounds |

Use an SHT20 breakout without pull-ups to a 5 V rail. Fit pull-ups to 3.3 V on SDA and SCL if the breakout lacks them. The soil signal must stay within the ESP32 input voltage limits. Fit a 100 kΩ pull-down from GPIO34 to GND so an unplugged probe tends toward the low fault threshold. Verify this behavior with your probe and wiring. The default dry and wet ADC values are placeholders. Use the serial monitor to calibrate the installed probe in representative dry and wet soil.

Use separate, correctly rated low-voltage power and active-high drivers for the pump and fan. Select driver modules compatible with 3.3 V logic, with an off-state input pull-down and protection suitable for each load. Verify the input polarity with test LEDs before connecting actuators. GPIO pins carry commands only. Keep the ESP32 powered separately from the loads during bench testing, and connect ground references where required by the chosen interfaces.

## Bench checkout

1. Connect the two sensors and an alarm LED, leaving the pump and fan disconnected.
2. Verify sensor values in the serial monitor. Disconnect the SHT20 temporarily and confirm the fault alarm.
3. Calibrate the soil readings and test the thresholds using LEDs on the command outputs.
4. After verifying the driver circuits, set `EnableActuators` to `true` to exercise the pump pulse and cooldown and the fan hysteresis.

Components and pin references derive from the [SHT20 datasheet](https://sensirion.com/products/catalog/SHT20) and [ESP32 ADC documentation](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html).
