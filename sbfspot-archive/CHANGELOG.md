# Changelog

## 0.2.1

- A day whose 5-minute values are mostly overwritten in the inverter is imported as a daily yield,
  not as a day with 0 W.

## 0.2.0

- New: import into the long-term statistics of existing Home Assistant sensors, with a preview that
  changes nothing.
- The app now has access to Home Assistant, which the import needs.
- Reading is confirmed with a Sunny Boy SB 5000TL-20.

## 0.1.0

- First version: reads daily yields and 5-minute values from the inverter's archive and saves them
  as CSV in `/share/sbfspot-archive`.
