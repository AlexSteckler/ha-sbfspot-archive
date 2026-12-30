# SBFspot Archive Reader

Reads the yield history an SMA Sunny Boy keeps in its own memory, over **Bluetooth**, and saves it
as CSV. For the time before Home Assistant was watching the inverter.

It runs once and stops. It never writes to the inverter: no setting, no command, not the clock.

For live values, use the [SBFspot MQTT bridge](https://github.com/Stinocon/addons/tree/master/sbfspot-mqtt)
by Stinocon, on which this app is based.

## Status

Early version. The program is tested against a simulated SBFspot; it has **not yet been confirmed
with a real inverter**. Reports are welcome.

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

## Options

| Option | Default | Meaning |
|---|---|---|
| `bt_address` | *(empty)* | Bluetooth address of the inverter, `AA:BB:CC:DD:EE:FF` |
| `password` | `0000` | The inverter's user password |
| `daily_months` | `1` | Months of daily yields to read, `0` to `300`. `0` skips them |
| `interval_days` | `0` | Days of 5-minute values to read, `0` to `300`. `0` skips them |
| `start_date` | *(empty)* | Read backwards from this date (`YYYY-MM-DD`) instead of from today |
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

The app does **not** import anything into Home Assistant's statistics.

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
