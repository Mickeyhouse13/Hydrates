"""Configurable instrument interfaces. EVERYTHING not confirmed is None (UNKNOWN); nothing here selects or assumes hardware.

Confirmed (owner): Olympus LCPLN50XIR, 50x / NA 0.65 / OFN 22 mm. Everything else about the camera, relay optics, illumination, Raman laser,
spectrometer and acquisition interfaces is UNKNOWN until equipment labels are read. Derived quantities (video FOV, um/pixel, Nyquist
sampling) return None with a reason until their inputs exist. Simultaneous Raman + video acquisition is UNVERIFIED.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field

from mh100.calculations import optics as o


@dataclass
class ObjectiveSpec:
    name: str = "Olympus LCPLN50XIR"
    magnification: float = 50.0
    na: float = 0.65
    ofn_mm: float = 22.0
    corrected_wavelength_nm: tuple = o.OBJ_WAVELENGTH_RANGE_NM     # Edmund listing: 700-1300 nm
    status: str = "confirmed from photograph (owner); drawing and listings used for envelope"


@dataclass
class CameraSpec:
    manufacturer: str | None = None
    model: str | None = None
    sensor_w_mm: float | None = None
    sensor_h_mm: float | None = None
    pixel_um: float | None = None
    max_fps: float | None = None
    bit_depth: int | None = None
    interface: str | None = None            # USB3 / GigE / CoaXPress / Camera Link ...
    hardware_timestamps: bool | None = None
    trigger_io: str | None = None


@dataclass
class RelaySpec:
    magnification: float | None = None
    adapter_model: str | None = None


@dataclass
class IlluminationSpec:
    source_type: str | None = None          # LED / halogen / laser ...
    wavelength_nm: float | None = None
    epi_available: bool | None = None
    control_interface: str | None = None


@dataclass
class RamanSpec:
    spectrometer: str | None = None
    laser_nm: float | None = None
    grating_g_per_mm: float | None = None
    integration_s: float | None = None
    software: str | None = None
    sdk_or_automation: str | None = None
    trigger_interface: str | None = None
    timestamps: str | None = None


@dataclass
class MicroscopeConfig:
    objective: ObjectiveSpec = field(default_factory=ObjectiveSpec)
    camera: CameraSpec = field(default_factory=CameraSpec)
    relay: RelaySpec = field(default_factory=RelaySpec)
    illumination: IlluminationSpec = field(default_factory=IlluminationSpec)
    raman: RamanSpec = field(default_factory=RamanSpec)
    simultaneous_raman_video: str = "UNVERIFIED"         # do not assume bright-field and Raman can run together

    def unresolved(self):
        out = []
        for sec in ("camera", "relay", "illumination", "raman"):
            for f in dataclasses.fields(getattr(self, sec)):
                if getattr(getattr(self, sec), f.name) is None:
                    out.append(f"{sec}.{f.name}")
        if self.simultaneous_raman_video == "UNVERIFIED":
            out.append("simultaneous_raman_video")
        return out

    def video_fov_mm(self):
        """(width, height, reason): None entries until sensor size and relay magnification exist."""
        c, r = self.camera, self.relay
        if c.sensor_w_mm is None or c.sensor_h_mm is None:
            return None, None, "camera sensor size UNKNOWN"
        if r.magnification is None:
            return None, None, "relay magnification UNKNOWN"
        m = self.objective.magnification * r.magnification
        return c.sensor_w_mm / m, c.sensor_h_mm / m, "ok"

    def um_per_px(self):
        c, r = self.camera, self.relay
        if c.pixel_um is None:
            return None, "camera pixel size UNKNOWN"
        if r.magnification is None:
            return None, "relay magnification UNKNOWN"
        return c.pixel_um / (self.objective.magnification * r.magnification), "ok"

    def nyquist_ok(self, wavelength_nm=550.0):
        u, why = self.um_per_px()
        if u is None:
            return None, why
        res = 0.61 * wavelength_nm * 1e-3 / self.objective.na
        return u <= res / 2, f"object pixel {u:.3f} um vs Rayleigh {res:.3f} um"

    def laser_vs_objective(self):
        """Is the Raman laser inside the objective's corrected range? UNVERIFIED until the laser wavelength is known."""
        lam = self.raman.laser_nm
        lo, hi = self.objective.corrected_wavelength_nm
        if lam is None:
            return "UNVERIFIED: laser wavelength unknown; objective corrected for %d-%d nm (IR objective)" % (lo, hi)
        if lo <= lam <= hi:
            return "inside the objective's corrected range"
        return f"OUTSIDE the corrected {lo}-{hi} nm range: expect focus shift, chromatic and transmission penalties (validate experimentally)"

    def to_json(self):
        return json.dumps({"objective": dataclasses.asdict(self.objective), "camera": dataclasses.asdict(self.camera), "relay": dataclasses.asdict(self.relay),
                           "illumination": dataclasses.asdict(self.illumination), "raman": dataclasses.asdict(self.raman),
                           "simultaneous_raman_video": self.simultaneous_raman_video, "unresolved": self.unresolved()}, indent=2)


# ---------------------------------------------------------------------------------------------------------------------------
# Three provenance categories. Only verified_installed_config may feed derived optical quantities (FOV, um/pixel, Nyquist).
# ---------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PublishedHistoricalConfig:
    """Chen/Pinho/Hartman 2017 (doi 10.1039/C7LC00645D). Evidence about THEIR apparatus; not verified for this laboratory."""
    instrument: str = "HORIBA LabRAM HR Evolution (Jobin-Yvon)"
    laser_nm: float = 532.0
    reported_source_power_mw: float = 48.0           # source power, NOT sample power
    objective: str = "Olympus MPlanN 10x / NA 0.25 / WD 10.6 mm"
    spectroscopic_detector: str = "Synapse EM CCD"    # a spectroscopic detector, NOT a live-video camera
    grating_g_per_mm: int = 1800
    exposure_s: float = 10.0
    video_pixel_scale_um: float = 2.78                # paper's propagation-tracking camera; model/sensor unknown
    video_fps: float = 15.0


@dataclass(frozen=True)
class ManufacturerReferenceConfig:
    """HORIBA LabRAM HR Evolution manual p.26 standard microscope (project-owner summary; manual PDF not independently read).
    A catalogue default: NOT installed hardware. No camera/sensor/relay numbers exist here on purpose."""
    microscope: str = "Olympus BX41 confocal microscope"
    video_camera: str = "HD USB colour video camera (model/sensor/relay not stated)"
    reflected_illumination: str = "white-light Kohler, adjustable intensity"
    transmitted_illumination: str = "white light, Abbe condenser"
    objective_turret: tuple = (10, 50, 100)
    mode_switching: str = "software-controlled visualisation <-> Raman"
    software: str = "HORIBA LabSpec 6"
    simultaneous_video_and_raman: str = "UNVERIFIED"


@dataclass(frozen=True)
class ObservedSoftwareConfig:
    """Settings OBSERVED in the laboratory software/photographs (owner report). Software states only: physical operating status, laser power at the sample,
    the camera behind the video controls and the TE Technology controller identity are NOT verified by these observations."""
    labspec_laser_options_nm: tuple = (532, 633, 785)       # '532nm_Edge', '633nm_Edge', '785nm_Edge'
    labspec_selected_laser_nm: int = 532
    labspec_selected_objective: str = "x50_Nir"
    labspec_detector: str = "Synapse BiDD"
    labspec_grating: str = "1800 (500nm)"
    nd_filter_percent: float = 3.2
    stage_configuration: str = "75x50mm"
    te_setpoint_c: float = 10.00
    te_sensor_reading_c: float = 9.82
    te_controller_address: int = 99
    te_com_port: str = "COM9"
    te_output_percent: float = -0.8
    lavolta_bps305_nominal: str = "0-30 V, 0-5 A (function in the thermal system UNVERIFIED)"
    physical_status_verified: bool = False


@dataclass
class InstrumentationConfig:
    observed_software_config: ObservedSoftwareConfig = field(default_factory=ObservedSoftwareConfig)
    published_historical_config: PublishedHistoricalConfig = field(default_factory=PublishedHistoricalConfig)
    manufacturer_reference_config: ManufacturerReferenceConfig = field(default_factory=ManufacturerReferenceConfig)
    verified_installed_config: MicroscopeConfig = field(default_factory=MicroscopeConfig)     # unknown (None) until physically identified
    automation_note: str = ("LabSpec 6 documents 'Script and ActiveX' (VBS scripting + ActiveX for external programs); a Python interface to LabSpec 6 "
                            "is NOT documented in what was found and is not assumed. EzSpec-SDK is described as targeting spectrometers/detectors, not LabSpec 6 (unconfirmed). "
                            "Availability on the installed system is unknown.")

    def video_fov_mm(self):
        """Derived ONLY from verified_installed_config; the Synapse EM CCD and manufacturer defaults are never used."""
        return self.verified_installed_config.video_fov_mm()

    def um_per_px(self):
        return self.verified_installed_config.um_per_px()

    def laser_check(self, objective: str):
        """Wavelength vs objective note using the INSTALLED laser only; the published 532 nm never counts as installed."""
        lam = self.verified_installed_config.raman.laser_nm
        if lam is None:
            return (f"UNVERIFIED: installed laser unknown (published apparatus used {self.published_historical_config.laser_nm:.0f} nm). "
                    + ("50x LCPLN50XIR is IR-corrected (700-1300 nm): do not assume it suits 532 nm Raman." if "50" in objective else
                       "10x MPlanN is the published Raman objective for that apparatus, not verified installed."))
        return self.verified_installed_config.laser_vs_objective()

    def unresolved(self):
        return ["verified_installed_config." + u for u in self.verified_installed_config.unresolved()] + ["labspec6_automation_interface"]
