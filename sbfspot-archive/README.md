# SBFspot Archive Reader

Reads the yield history an SMA Sunny Boy keeps in its own memory, over **Bluetooth**, saves it as
CSV and imports it into the statistics of your Home Assistant sensors. For the time before Home
Assistant was watching the inverter.

It runs once and stops. It never writes to the inverter: no setting, no command, not the clock.

For live values, use the [SBFspot MQTT bridge](https://github.com/Stinocon/addons/tree/master/sbfspot-mqtt)
by Stinocon, on which this app is based.

## Status

Early version. Reading is confirmed with a Sunny Boy SB 5000TL-20, which returned every day since it
was installed 16 years earlier. The import is tested against a simulated Home Assistant only; **make
a backup before you use it**. Reports are welcome.

## Requirements

- Home Assistant OS on `amd64` or `aarch64`, with Bluetooth in range of the inverter
- An SMA inverter with Bluetooth, its Bluetooth address and its **user** password
- **No other Bluetooth master connected.** Stop the SBFspot MQTT bridge, Sunny Explorer or Sunny
  Beam first: the inverter answers only one at a time.

## Usage

1. Add `https://github.com/AlexSteckler/ha-sbfspot-archive` as a repository in the Home Assistant
   app store and install **SBFspot Archive Reader**. Home Assistant compiles SBFspot on your
   machine, so the installation takes a while.
2. Enter `bt_address` and `password`.
3. Stop every other Bluetooth master.
4. Start the app with the default of one month and check the log.
5. If that worked, raise `daily_months` and `interval_days` and start it again.
6. Start your other Bluetooth app again.
7. To see the history in Home Assistant, continue with [Import](#import).

## Options

| Option | Default | Meaning |
|---|---|---|
| `bt_address` | *(empty)* | Bluetooth address of the inverter, `AA:BB:CC:DD:EE:FF` |
| `password` | `0000` | The inverter's user password |
| `daily_months` | `1` | Months of daily yields to read, `0` to `300`. `0` skips them |
| `interval_days` | `0` | Days of 5-minute values to read, `0` to `300`. `0` skips them |
| `start_date` | *(empty)* | Read backwards from this date (`YYYY-MM-DD`) instead of from today |
| `import_mode` | `off` | `preview` shows what would be imported, `import` writes it |
| `energy_entity` | *(empty)* | Sensor with the **lifetime** energy of this inverter, for example `sensor.…_energy_total` |
| `power_entity` | *(empty)* | Sensor with its AC power. Filled from 5-minute values only |
| `print_data` | `true` | Also print the meter readings to the log |
| `debug` | `false` | Show SBFspot's full output. It can contain the password and serial number, so do not post it unchecked |

How far back the memory goes depends on the inverter. You can ask for more than there is: reading
ends at the first period (12 months or 7 days) without any data.

## Result

In `/share/sbfspot-archive`:

| File | Columns |
|---|---|
| `daily.csv` | `date`, `total_kwh` (meter reading), `day_kwh` |
| `intervals.csv` | `time` (with UTC offset), `total_kwh` (meter reading), `power_kw` |

Later runs add to these files; a value that is read again replaces the old one. After a gap,
`day_kwh` covers all days since the previous record, while `total_kwh` is always the meter reading.

## Import

The import fills the **long-term statistics** of sensors you already have, such as those of the
SBFspot MQTT bridge. It works from the CSV files, so the inverter is not needed for it.

1. Let the live sensors run for an hour or two, so that they have statistics of their own.
2. Make a backup of Home Assistant.
3. Set `daily_months` and `interval_days` to `0`, enter `energy_entity`, `power_entity` or both, set
   `import_mode` to `preview` and start the app. The log shows the period and the yield per year.
4. If that looks right, set `import_mode` to `import` and start it again.
5. Set `import_mode` back to `off`.

What it does:

- Only hours **before** the sensor's own first statistic are written. Running it again writes the
  same values again and counts nothing twice.
- For `energy_entity`, the running sum becomes the meter reading. The sensor's own sums, which began
  at 0, are raised once by a fixed amount for that. Its yields per hour or day do not change.
- Days with only a daily yield get it in one piece at noon. Days with 5-minute values get hours.
- A day whose 5-minute values are incomplete, usually the oldest one, counts as a day with only a
  daily yield.
- Hours of a day with 5-minute values but without any reading count as 0 W, because the inverter sleeps at night.
- It refuses to import a meter that runs backwards or does not fit the sensor's first value.

What it cannot do: fill temperature, voltage, current or frequency, which the inverter does not
store, or add entries to a sensor's detailed state history. Use statistics cards or the Energy
dashboard to display the values. To undo an import, restore the backup.

## Troubleshooting

- **SBFspot failed 3 times:** usually another Bluetooth master is still connected, or the inverter
  is out of range. `debug: true` shows SBFspot's own message.
- **The inverter rejected the user password:** the app does not try again by itself. Use the user
  password, not the installer password.
- **Nothing received for …:** the inverter has no data for that period, or the connection dropped.
  Reading the period again with `start_date` is safe.

## Credits

- **[Stinocon](https://github.com/Stinocon)** (Stefano Conter) made the
  [SBFspot MQTT bridge](https://github.com/Stinocon/addons/tree/master/sbfspot-mqtt). The container
  build, the SBFspot configuration, the read-only approach and the artwork come from there. MIT.
- **[SBFspot](https://github.com/SBFspot/SBFspot)** by SBF does the talking to the inverter. It is
  compiled unmodified and licensed **CC BY-NC-SA 3.0**, which excludes commercial use.

Not affiliated with or endorsed by SMA Solar Technology AG, Stinocon or the SBFspot project.
