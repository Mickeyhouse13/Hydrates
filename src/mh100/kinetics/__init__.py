"""MH-100 Kinetics & Figure Studio: reproduces the published Chen, Pinho & Hartman (2017)
analyses (Figs. 3-8) from the repository's own modules, extends the growth-kinetics engine
(Eq. 10) with an alternative heat-transfer-only bound, fits a separate MH-100-specific
model to MH-100 measurements only, and provides CSV/SVG/PNG/PDF export.

Nothing here commands any instrument. Every figure is either (a) computed directly from
the repository's existing calculation modules (mh100.calculations.chen_model,
mh100.calculations.equilibrium) or (b) built from evidence an operator already recorded
on a ProtocolRun (mh100.protocols.runner) via the guided Protocol Explorer -- never an
independently fabricated number standing in for a measurement.
"""
