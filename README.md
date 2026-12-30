# SBFspot Archive Reader for Home Assistant

A Home Assistant app (add-on) that reads the **stored yield history** from SMA inverters over
Bluetooth, using [SBFspot](https://github.com/SBFspot/SBFspot): daily yields and 5-minute values
from before Home Assistant was connected. It saves them as CSV and can import them into the
statistics of your existing sensors, so that your charts and the Energy dashboard reach back too.

**Early version.** Reading is confirmed with a Sunny Boy SB 5000TL-20.

## Installation

In the Home Assistant app store, open the top-right menu, choose **Repositories** and add:

```
https://github.com/AlexSteckler/ha-sbfspot-archive
```

Then install **SBFspot Archive Reader**. Usage, options and output:
**[`sbfspot-archive/README.md`](sbfspot-archive/README.md)** ·
[changelog](sbfspot-archive/CHANGELOG.md)

## Thanks to Stinocon

This repository is a fork of **[Stinocon/addons](https://github.com/Stinocon/addons)** by
[Stinocon](https://github.com/Stinocon) (Stefano Conter). The Archive Reader builds on the SBFspot
MQTT bridge from there, which reads the inverter's **live** values. If you want those, install it
from the original repository. The two complement each other, but must not run at the same time:
the inverter accepts one Bluetooth connection.

The other apps of the original repository are not part of this fork; you find them at
[Stinocon/addons](https://github.com/Stinocon/addons).

## Issues

Problems with the Archive Reader belong [here](https://github.com/AlexSteckler/ha-sbfspot-archive/issues),
not with Stinocon or SBFspot. Remove password, Bluetooth address and serial number from logs first.

## Licence

The code in this repository is MIT, see [`LICENSE`](LICENSE). SBFspot, which is compiled into the
app, is licensed CC BY-NC-SA 3.0 and must not be used commercially. Details:
[`NOTICE.md`](NOTICE.md).
