"""Scan ingress: one log of scans, one independent follower per destination.

Read in this order: `record` (what a scan is), `log` (the only stored state),
`follower` (how a destination catches up). `source`, `destinations` and `screen` are
the edges, and `app` wires them together.
"""
