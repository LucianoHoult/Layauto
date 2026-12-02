"""Resolve the synthetic validation obligations against the selected closed run."""
from layauto_v2.domain.validation_profile import FrozenPolicyError, ValidationProfile, read_profile

from .binding import ValidationInputs, ValidationPrerequisiteError


def load_profile(ctx: ValidationInputs) -> ValidationProfile:
    try:
        return read_profile(ctx.inputs, ctx.snapshot)
    except FrozenPolicyError as exc:
        raise ValidationPrerequisiteError('UnsupportedValidationPolicy', exc.location, str(exc),
                                          closure_ref=ctx.closure_ref, run_record_ref=ctx.record_ref,
                                          final_snapshot_ref=ctx.record.final_snapshot_ref) from exc
