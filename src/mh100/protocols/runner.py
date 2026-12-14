"""Guided-execution state machine for a single protocol run.

Rules enforced here (per the design basis and the protocol-explorer spec):
  - A step is marked "completed" ONLY when its required evidence (definitions.Evidence)
    has been supplied AND the operator has explicitly confirmed it. Reaching a target
    temperature or pressure is never, by itself, sufficient to complete a step.
  - Navigating to a previous step for inspection does not overwrite its recorded result;
    only re-confirming that step (explicitly) can change already-recorded evidence.
  - This module does not talk to any instrument. It is pure bookkeeping: step order,
    status, evidence, timestamps, notes/deviations. Whatever confirms "temperature_stable"
    or "pressure_stable" evidence is a human operator reading a web-app monitoring panel
    (or, in SIMULATION/REPLAY, a synthetic/recorded value) -- this module does not and
    must not issue any control command.
"""
from __future__ import annotations

import dataclasses
import time
from enum import Enum

from .definitions import Evidence, ProtocolStep, ProtocolTemplate, build


class StepStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class RunStatus(str, Enum):
    NOT_STARTED = "not_started"
    RUNNING = "running"
    PAUSED = "paused"
    ENDED = "ended"


class ProtocolRunError(RuntimeError):
    pass


@dataclasses.dataclass
class StepRecord:
    step: ProtocolStep
    status: StepStatus = StepStatus.PENDING
    started_t_s: float | None = None
    completed_t_s: float | None = None
    operator_confirmed: bool = False
    evidence: dict[str, object] = dataclasses.field(default_factory=dict)   # Evidence.value -> payload
    notes: str = ""
    deviations: str = ""

    def elapsed_s(self, now_s: float) -> float | None:
        if self.started_t_s is None:
            return None
        end = self.completed_t_s if self.completed_t_s is not None else now_s
        return end - self.started_t_s

    def missing_evidence(self) -> list[str]:
        """Required evidence keys not yet present. OPERATOR_CONFIRMATION is only present once
        `operator_confirmed=True` has been recorded via confirm_step() -- see that method."""
        return [e.value for e in self.step.required_evidence if e.value not in self.evidence]

    def can_complete(self) -> bool:
        """A step can complete only when every required evidence key has been supplied,
        OPERATOR_CONFIRMATION included. A temperature/pressure reading matching the target
        is never, by itself, sufficient -- it is just one possible evidence payload."""
        return len(self.missing_evidence()) == 0

    def to_dict(self, now_s: float | None = None) -> dict:
        return {
            "id": self.step.id, "title": self.step.title, "purpose": self.step.purpose,
            "scientific_basis": self.step.scientific_basis,
            "target": dataclasses.asdict(self.step.target) if self.step.target else None,
            "measurement_requirements": list(self.step.measurement_requirements),
            "expected_observations": self.step.expected_observations,
            "required_evidence": [e.value for e in self.step.required_evidence],
            "apparatus_note": self.step.apparatus_note,
            "historical_reference_only": self.step.historical_reference_only,
            **({"role": self.step.role} if self.step.role else {}),
            "status": self.status.value,
            "started_t_s": self.started_t_s, "completed_t_s": self.completed_t_s,
            "elapsed_s": self.elapsed_s(now_s) if now_s is not None else None,
            "operator_confirmed": self.operator_confirmed,
            "evidence": self.evidence, "notes": self.notes, "deviations": self.deviations,
            "missing_evidence": self.missing_evidence(),
            "can_complete": self.can_complete(),
        }


class ProtocolRun:
    """One guided execution of a ProtocolTemplate. Monitoring-only: advancing a step
    never sends a command to any instrument; it only changes bookkeeping state."""

    def __init__(self, template: ProtocolTemplate, *, run_id: str, experiment_id: str | None = None,
                 clock=time.monotonic):
        self.template = template
        self.run_id = run_id
        self.experiment_id = experiment_id
        self._clock = clock
        self.status = RunStatus.NOT_STARTED
        self.current_index = 0
        self.records: list[StepRecord] = [StepRecord(step=s) for s in template.steps]
        self.created_t_s = clock()
        self.ended_t_s: float | None = None
        self.run_notes = ""

    # -- helpers --------------------------------------------------------

    @property
    def current(self) -> StepRecord:
        return self.records[self.current_index]

    def _require_running(self):
        if self.status not in (RunStatus.RUNNING, RunStatus.NOT_STARTED):
            raise ProtocolRunError(f"run is {self.status.value}; resume it before navigating or confirming steps")

    # -- lifecycle --------------------------------------------------------

    def start(self):
        if self.status != RunStatus.NOT_STARTED:
            raise ProtocolRunError(f"run already {self.status.value}")
        self.status = RunStatus.RUNNING
        rec = self.records[0]
        rec.status = StepStatus.ACTIVE
        rec.started_t_s = self._clock()

    def pause(self):
        self._require_running()
        self.status = RunStatus.PAUSED

    def resume(self):
        if self.status != RunStatus.PAUSED:
            raise ProtocolRunError(f"run is {self.status.value}, not paused")
        self.status = RunStatus.RUNNING

    def end(self, *, final_notes: str = ""):
        if self.status == RunStatus.ENDED:
            return
        self.status = RunStatus.ENDED
        self.ended_t_s = self._clock()
        if final_notes:
            self.run_notes = (self.run_notes + "\n" + final_notes).strip()

    # -- navigation --------------------------------------------------------

    def next(self) -> StepRecord:
        """Advance to the next step. The CURRENT step must already be completed or
        explicitly skipped -- next() never silently marks a step complete."""
        self._require_running()
        rec = self.current
        if rec.status not in (StepStatus.COMPLETED, StepStatus.SKIPPED):
            raise ProtocolRunError(
                f"step '{rec.step.id}' is not completed (missing evidence: {rec.missing_evidence()}); "
                "confirm it or explicitly skip it before advancing"
            )
        if self.current_index >= len(self.records) - 1:
            raise ProtocolRunError("already at the last step")
        self.current_index += 1
        nxt = self.current
        if nxt.status == StepStatus.PENDING:
            nxt.status = StepStatus.ACTIVE
            nxt.started_t_s = self._clock()
        return nxt

    def previous(self) -> StepRecord:
        """Move the cursor back to inspect an earlier step. This NEVER clears or overwrites
        that step's recorded evidence/status -- inspecting is read-only with respect to
        prior results. Only an explicit confirm_step() call against that step changes it."""
        self._require_running()
        if self.current_index == 0:
            raise ProtocolRunError("already at the first step")
        self.current_index -= 1
        return self.current

    def goto(self, index: int) -> StepRecord:
        """Jump directly to a step index for inspection (same no-overwrite guarantee as previous())."""
        self._require_running()
        if not (0 <= index < len(self.records)):
            raise ProtocolRunError(f"step index {index} out of range")
        self.current_index = index
        return self.current

    # -- evidence / confirmation --------------------------------------------------------

    def attach_evidence(self, evidence_key: str, payload: object, *, step_index: int | None = None):
        """Attach one piece of evidence to a step (defaults to the current step)."""
        idx = self.current_index if step_index is None else step_index
        rec = self.records[idx]
        valid_keys = {e.value for e in Evidence}
        if evidence_key not in valid_keys:
            raise ProtocolRunError(f"unknown evidence key '{evidence_key}'; choices: {sorted(valid_keys)}")
        rec.evidence[evidence_key] = payload

    def confirm_step(self, *, operator_confirmed: bool, notes: str = "", deviations: str = "",
                      step_index: int | None = None) -> StepRecord:
        """Operator confirms a step. This is the ONLY way a step becomes COMPLETED -- it
        requires operator_confirmed=True and all required evidence already attached via
        attach_evidence(). A temperature/pressure reading matching the target is never,
        by itself, enough."""
        self._require_running()
        idx = self.current_index if step_index is None else step_index
        rec = self.records[idx]
        rec.operator_confirmed = operator_confirmed
        if operator_confirmed:
            rec.evidence[Evidence.OPERATOR_CONFIRMATION.value] = True
        else:
            rec.evidence.pop(Evidence.OPERATOR_CONFIRMATION.value, None)
        if notes:
            rec.notes = (rec.notes + "\n" + notes).strip()
        if deviations:
            rec.deviations = (rec.deviations + "\n" + deviations).strip()
        if not rec.can_complete():
            raise ProtocolRunError(
                f"cannot complete step '{rec.step.id}': missing evidence {rec.missing_evidence()} "
                f"or operator_confirmed={operator_confirmed}"
            )
        rec.status = StepStatus.COMPLETED
        rec.completed_t_s = self._clock()
        return rec

    def skip_step(self, *, reason: str, step_index: int | None = None) -> StepRecord:
        """Explicitly skip a step (e.g. not applicable to this run), recording why."""
        self._require_running()
        idx = self.current_index if step_index is None else step_index
        rec = self.records[idx]
        rec.status = StepStatus.SKIPPED
        rec.deviations = (rec.deviations + "\n" + f"SKIPPED: {reason}").strip()
        rec.completed_t_s = self._clock()
        return rec

    def add_note(self, note: str, *, step_index: int | None = None):
        idx = self.current_index if step_index is None else step_index
        rec = self.records[idx]
        rec.notes = (rec.notes + "\n" + note).strip() if rec.notes else note

    # -- summary --------------------------------------------------------

    def progress(self) -> dict:
        n = len(self.records)
        done = sum(1 for r in self.records if r.status in (StepStatus.COMPLETED, StepStatus.SKIPPED))
        return {"completed": done, "total": n, "fraction": done / n if n else 0.0, "current_index": self.current_index}

    def to_dict(self) -> dict:
        now = self._clock()
        return {
            "run_id": self.run_id, "experiment_id": self.experiment_id,
            "template": {"id": self.template.id, "name": self.template.name, "version": self.template.version,
                         "reference": self.template.reference, "historical_reference": self.template.historical_reference,
                         "validated_for_mh100": self.template.validated_for_mh100, "summary": self.template.summary,
                         "safety_note": self.template.safety_note, "gas": self.template.gas,
                         "t_eq_source": self.template.t_eq_source,
                         **({"settings": self.template.settings} if self.template.settings else {})},
            "status": self.status.value, "current_index": self.current_index,
            "created_t_s": self.created_t_s, "ended_t_s": self.ended_t_s, "run_notes": self.run_notes,
            "progress": self.progress(),
            "steps": [r.to_dict(now) for r in self.records],
        }
