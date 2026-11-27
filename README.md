# murmur-wow-forever

Murmur is a Linux push-to-talk voice helper for World of Warcraft.

## Launch Murmur with WoW from Steam

Install Murmur by following [murmur/README.md](./murmur/README.md). Then open the
World of Warcraft game's **Properties → General → Launch Options** in Steam and
enter the command printed by the installer, keeping `%command%` at the end:

```text
"/absolute/path/to/murmur/bin/murmur" wrap %command%
```

The wrapper starts Murmur in the background without opening a terminal, runs
Steam's game command, and stops Murmur when the game command exits. Murmur also
watches the WoW process and exits shortly after it disappears, including if
Steam exits unexpectedly.
