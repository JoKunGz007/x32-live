# x32-live

Tools and notes for running live sound on a Behringer X32 from a Windows laptop.

- `x32peek.py` (planned): read-only status over the X32's OSC interface (UDP 10023): channel names, faders, mutes, routing, meters.
- Control apps: Behringer X32-Edit for Windows (official, free; the version must match the desk firmware), or Mixing Station (paid).
- Connection: Ethernet from the X32 to the laptop with a manual IP in the desk's subnet and no gateway, so internet stays on Wi-Fi. See `NOTES.md`.
