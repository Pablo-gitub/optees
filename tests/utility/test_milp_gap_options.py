from copy import deepcopy

import pytest

from optees.utility import milp_utils
from optees.utility.milp_json_io import milp_model_from_dict, milp_model_to_dict
from optees.application.codecs.milp_result_codec import MILPResultCodec
from optees.domain.entities.milp.solution import MILPSolution
from optees.application.usecases.solve_milp_usecase import SolveMILPUseCase


def payload():
    return {
        "version": "1",
        "variables": [{"name": "x", "integrality": "I", "lb": 0, "ub": 4}],
        "objective": {"sense": "min", "coefficients": [1], "offset": 7},
        "constraints": [],
        "solver": {"mip_gap": 0, "mip_abs_gap": 0.001},
    }


@pytest.mark.parametrize("field", ["mip_gap", "mip_abs_gap"])
@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), "0.01", "bad", True, [], {}])
def test_invalid_gap(field, value):
    data = payload()
    data["solver"][field] = value
    with pytest.raises(ValueError, match=field):
        milp_model_from_dict(data)
    with pytest.raises(ValueError, match=field):
        milp_utils._normalize({"c": [1], field: value})


def test_roundtrip_and_mutations_preserve_absolute_gap():
    model = milp_model_from_dict(payload())
    assert milp_model_to_dict(model)["solver"]["mip_abs_gap"] == 0.001
    models = [
        model.add_variable(),
        model.remove_variable(0),
        model.set_variable_label(0, "a"),
        model.set_variable_bounds(0, 0, 3),
        model.set_variable_integrality(0, "B"),
        model.set_objective_sense("max"),
        model.set_objective_coef(0, 2),
        model.set_objective_offset(4),
        model.add_constraint(),
    ]
    constrained = model.add_constraint()
    models += [
        constrained.remove_constraint(0),
        constrained.set_constraint_coef(0, 0, 1),
        constrained.set_constraint_relation(0, "="),
        constrained.set_constraint_rhs(0, 2),
    ]
    assert all(item.mip_abs_gap == 0.001 for item in models)
    assert model.with_solver_options(mip_gap=0.1).mip_abs_gap == 0.001
    assert model.with_solver_options(mip_abs_gap=None).mip_abs_gap is None


@pytest.mark.parametrize("backend", ["cp-sat", "cbc"])
@pytest.mark.parametrize("sense", ["min", "max"])
def test_real_backend_gap_and_offset(backend, sense):
    data = payload()
    data["objective"]["sense"] = sense
    if backend == "cbc":
        data["objective"]["coefficients"] = [0.5]
    model = milp_model_from_dict(data)
    problem = SolveMILPUseCase(None)._map_model_to_problem(model)
    status, objective, values, extras = milp_utils.solve_milp(problem)
    assert status == "Optimal"
    assert extras["backend"] == backend
    assert extras["best_bound"] == pytest.approx(objective)
    assert extras["absolute_gap"] == pytest.approx(0)
    assert extras["mip_gap_requested"] == 0
    assert extras["mip_gap_applied"] is True
    assert extras["mip_abs_gap_requested"] == 0.001
    assert extras["mip_abs_gap_applied"] is (backend == "cp-sat")
    result = MILPResultCodec().serialize(
        MILPSolution.from_utility_tuple(status, objective, values, extras)
    )
    assert result.diagnostics["mip_abs_gap_applied"] is (backend == "cp-sat")
    assert any("CBC" in warning for warning in result.warnings) is (backend == "cbc")


@pytest.mark.parametrize("coefficient", [1, 0.5])
def test_absent_options_keep_default_execution(coefficient):
    data = deepcopy(payload())
    del data["solver"]
    data["objective"]["coefficients"] = [coefficient]
    model = milp_model_from_dict(data)
    assert "solver" not in milp_model_to_dict(model)
    problem = SolveMILPUseCase(None)._map_model_to_problem(model)
    status, objective, _, extras = milp_utils.solve_milp(problem)
    assert status == "Optimal" and objective == 7
    assert extras["mip_gap_applied"] is False
    assert extras["mip_abs_gap_applied"] is False


def test_zero_absolute_gap_is_explicitly_applied():
    _, _, _, extras = milp_utils.solve_milp(
        {"c": [1], "integrality": ["I"], "bounds": [(0, 4)], "mip_abs_gap": 0}
    )
    assert extras["mip_abs_gap_requested"] == 0
    assert extras["mip_abs_gap_applied"] is True


def test_feasible_small_gap_is_not_promoted():
    result = MILPResultCodec().serialize(
        MILPSolution.from_utility_tuple(
            "Feasible",
            0.00002,
            {"x": 1},
            {
                "backend": "cbc",
                "best_bound": 0,
                "absolute_gap": 0.00002,
                "mip_abs_gap_requested": 0.001,
                "mip_abs_gap_applied": False,
                "termination_reason": "time_limit",
            },
        )
    )
    assert result.mathematical_status.value == "feasible"
    assert result.termination_reason.value == "time_limit"


def test_cp_sat_receives_native_parameters(monkeypatch):
    captured = {}
    original = milp_utils.cp_model.CpSolver.Solve

    def solve(self, model):
        captured["relative"] = self.parameters.relative_gap_limit
        captured["absolute"] = self.parameters.absolute_gap_limit
        return original(self, model)

    monkeypatch.setattr(milp_utils.cp_model.CpSolver, "Solve", solve)
    milp_utils.solve_milp(
        {"c": [1], "integrality": ["I"], "bounds": [(0, 4)], "mip_gap": 0.02, "mip_abs_gap": 0.001}
    )
    assert captured == {"relative": 0.02, "absolute": 0.001}


def test_cbc_receives_generic_relative_parameter(monkeypatch):
    captured = []
    original = milp_utils.pywraplp.Solver.Solve

    def solve(self, *args):
        captured.append(
            args[0].GetDoubleParam(milp_utils.pywraplp.MPSolverParameters.RELATIVE_MIP_GAP)
        )
        return original(self, *args)

    monkeypatch.setattr(milp_utils.pywraplp.Solver, "Solve", solve)
    milp_utils.solve_milp({"c": [0.5], "integrality": ["I"], "bounds": [(0, 4)], "mip_gap": 0.02})
    assert captured == [0.02]


def test_public_schema_accepts_absolute_gap():
    from jsonschema import Draft202012Validator
    from optees.composition.local_agent import _milp_input_schema

    validator = Draft202012Validator(_milp_input_schema())
    validator.validate(payload())
    data = payload()
    data["solver"]["mip_abs_gap"] = -1
    assert list(validator.iter_errors(data))


@pytest.mark.gui
def test_desktop_controller_preserves_imported_gap():
    from optees.presentation.controllers.milp_controller import MILPController

    controller = MILPController()
    controller.load_model(milp_model_from_dict(payload()))
    controller.set_solver_options(time_limit=20, mip_gap=0.02)
    assert controller.model().mip_abs_gap == 0.001
