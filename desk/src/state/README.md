Shared desk state. Svelte 5 rune modules hold the selected lifecycle, the chart range, the market pin, and the refresh loop. Plain modules next to them are the parts unit tests can run without the Svelte compiler: the address parser, the 12 second loop, the score label, and snapshot text.

The market screen resets the rune fields when it mounts, so a visit to `#/kit` and back starts from the address again. Auto-refresh stays off until the checkbox is checked. The loop calls refresh every 12 seconds only while that box is on.
