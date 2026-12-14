"""VerdictLoom local tests: controlled model/runtime outputs, no network, no GenVM.

Run:  python3 tests/test_verdict_loom.py -v
"""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "contracts" / "VerdictLoom.py"


class UserError(Exception):
    pass


class Return:
    def __init__(self, calldata):
        self.calldata = calldata


def load():
    """Install a minimal genlayer stub, then import the real contract source."""
    runtime = types.SimpleNamespace(output=None, second=None, mutate=None, phase=0, prompts=[])

    gl = types.ModuleType("genlayer")
    gl.contract = types.SimpleNamespace(Contract=object)
    gl.storage = types.SimpleNamespace(TreeMap=dict)
    gl.public = types.SimpleNamespace(write=lambda x: x, view=lambda x: x)
    gl.message = types.SimpleNamespace(sender_address="0x" + "1" * 40)

    def prompt(text, response_format):
        runtime.prompts.append(text)
        output = runtime.second if runtime.phase and runtime.second is not None else runtime.output
        if isinstance(output, Exception):
            raise output
        return copy.deepcopy(output)

    def run(leader, validator):
        runtime.phase = 0
        value = leader()
        if runtime.mutate:
            value = runtime.mutate(copy.deepcopy(value))
        runtime.phase = 1
        if not validator(Return(value)):
            raise AssertionError("Receipt disagreement")
        return value

    gl.nondet = types.SimpleNamespace(exec_prompt=prompt)
    gl.vm = types.SimpleNamespace(UserError=UserError, Return=Return, run_nondet_default=run)

    types_module = types.ModuleType("genlayer.types")
    types_module.u64 = int
    types_module.__all__ = ["u64"]

    previous = {key: sys.modules.get(key) for key in ["genlayer", "genlayer.types"]}
    sys.modules.update({"genlayer": gl, "genlayer.types": types_module})
    try:
        spec = importlib.util.spec_from_file_location("VerdictLoom", SOURCE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for key, value in previous.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value

    contract = module.VerdictLoom()
    contract.cases = {}
    contract.attempts = {}
    return module, contract, runtime, gl


class VerdictLoomTests(unittest.TestCase):
    def setUp(self):
        self.m, self.c, self.r, self.gl = load()
        self.options = [
            {"key": "alpha", "label": "Ship the release candidate"},
            {"key": "beta", "label": "Hold the release candidate"},
        ]
        self.r.output = {
            "ballots": [
                {"scores": [9, 4], "note": "Alpha clears every gate."},
                {"scores": [8, 5], "note": "Beta is close but behind."},
                {"scores": [7, 3], "note": "Alpha leads on merit."},
            ],
            "caveat": "NONE",
        }

    def open(self, options=None):
        return self.c.open_case(
            "Release board",
            "Which option should the release board pick?",
            json.dumps(options or self.options),
        )

    def assess(self, case_id=0):
        return self.c.assess(case_id, self.c.get_case(case_id)["case_hash"])

    # 1 ---------------------------------------------------------------------
    def test_certification_activation_and_deterministic_lookup(self):
        self.open()
        result = self.assess()
        self.assertEqual(result["decision"], "CERTIFIED")
        self.assertEqual(result["aggregate"]["medians"], [8, 4])
        self.assertEqual(result["aggregate"]["ranking"], [0, 1])
        self.assertEqual(result["aggregate"]["margin"], 4)
        self.assertEqual(result["aggregate"]["quorum"], 3)
        self.assertEqual(self.c.get_case(0)["status"], "CERTIFIED")

        item = self.c.get_case(0)
        certificate = self.c.activate(0, item["receipt_hash"])
        self.assertEqual(self.c.get_case(0)["status"], "ACTIVE")

        won = self.c.verdict(0, certificate, "alpha")
        lost = self.c.verdict(0, certificate, "beta")
        self.assertTrue(won["selected"])
        self.assertEqual((won["rank"], won["median"]), (0, 8))
        self.assertEqual((lost["selected"], lost["rank"], lost["median"]), (False, 1, 4))
        self.assertEqual(won["model_calls"], 0)
        self.assertEqual(len(self.r.prompts), 2)

    # 2 ---------------------------------------------------------------------
    def test_aggregate_matches_independent_reference(self):
        flags = [
            {"key": "a", "label": "Option A"},
            {"key": "b", "label": "Option B"},
            {"key": "c", "label": "Option C"},
        ]
        ballots = [
            {"scores": [6, 7, 1], "note": "n1"},
            {"scores": [9, 2, 4], "note": "n2"},
            {"scores": [4, 8, 0], "note": "n3"},
        ]
        actual = self.m.aggregate(ballots, flags)

        def median_of(values):
            ordered = sorted(values)
            return ordered[len(ordered) // 2]

        reference_medians = [median_of([b["scores"][i] for b in ballots]) for i in range(3)]
        reference_ranking = sorted(range(3), key=lambda i: (-reference_medians[i], i))
        self.assertEqual(actual["medians"], reference_medians)
        self.assertEqual(actual["ranking"], reference_ranking)
        self.assertEqual(actual["winner"], reference_ranking[0])
        self.assertEqual(actual["margin"],
                         reference_medians[reference_ranking[0]] - reference_medians[reference_ranking[1]])

        # Exact ties resolve by option order and never clear the margin.
        tied = self.m.aggregate([{"scores": [5, 5]}] * 2, flags[:2])
        self.assertEqual(tied["ranking"], [0, 1])
        self.assertEqual(tied["margin"], 0)

    # 3 ---------------------------------------------------------------------
    def test_contested_by_margin_is_retried_then_final(self):
        self.open()
        self.r.output = {
            "ballots": [
                {"scores": [6, 5], "note": "n1"},
                {"scores": [5, 6], "note": "n2"},
                {"scores": [6, 5], "note": "n3"},
            ],
            "caveat": "NONE",
        }
        first = self.assess()
        self.assertEqual(first["decision"], "CONTESTED")
        self.assertEqual(first["aggregate"]["margin"], 1)
        self.assertEqual(self.c.get_case(0)["status"], "RETRYABLE")
        with self.assertRaises(UserError):
            self.c.activate(0, self.c.get_case(0)["receipt_hash"])

        second = self.assess()
        self.assertEqual(second["decision"], "CONTESTED")
        self.assertEqual(self.c.get_case(0)["status"], "CONTESTED_FINAL")
        with self.assertRaises(UserError):
            self.assess()

    # 4 ---------------------------------------------------------------------
    def test_split_opposition_fails_quorum(self):
        self.open([
            {"key": "a", "label": "Option A"},
            {"key": "b", "label": "Option B"},
            {"key": "c", "label": "Option C"},
        ])
        self.r.output = {
            "ballots": [
                {"scores": [10, 0, 0], "note": "n1"},
                {"scores": [5, 9, 0], "note": "n2"},
                {"scores": [5, 0, 9], "note": "n3"},
            ],
            "caveat": "NONE",
        }
        result = self.assess()
        self.assertEqual(result["decision"], "CONTESTED")
        self.assertEqual(result["aggregate"]["medians"], [5, 0, 0])
        self.assertEqual(result["aggregate"]["quorum"], 1)
        self.assertFalse(result["aggregate"]["quorum_ok"])

    # 5 ---------------------------------------------------------------------
    def test_uncertain_and_malformed_ballots_never_activate(self):
        self.open()
        self.r.output = {"ballots": [{"scores": [1, 2], "note": "n"}] * 3, "caveat": "CONTEXT_GAP"}
        self.assertEqual(self.assess()["decision"], "UNRESOLVED")

        self.r.output = {
            "ballots": [
                {"scores": [11, 0], "note": "n1"},
                {"scores": [8, 5], "note": "n2"},
                {"scores": [7, 3], "note": "n3"},
            ],
            "caveat": "NONE",
        }
        self.assertEqual(self.assess()["decision"], "UNRESOLVED")
        self.assertEqual(self.c.get_case(0)["status"], "UNRESOLVED_FINAL")
        self.assertIsNone(self.c.get_attempt(0, 1)["ballots"])
        with self.assertRaises(UserError):
            self.assess()
        with self.assertRaises(UserError):
            self.c.activate(0, self.c.get_case(0)["receipt_hash"])

    # 6 ---------------------------------------------------------------------
    def test_owner_and_hash_guards(self):
        self.open()
        self.gl.message.sender_address = "0x" + "2" * 40
        with self.assertRaises(UserError):
            self.assess()
        with self.assertRaises(UserError):
            self.c.cancel(0)
        self.gl.message.sender_address = "0x" + "1" * 40
        with self.assertRaises(UserError):
            self.c.assess(0, "0" * 64)
        self.assess()
        with self.assertRaises(UserError):
            self.c.activate(0, "f" * 64)

    # 7 ---------------------------------------------------------------------
    def test_activation_once_cancel_and_certificate_binding(self):
        self.open()
        self.assess()
        item = self.c.get_case(0)
        certificate = self.c.activate(0, item["receipt_hash"])
        with self.assertRaises(UserError):
            self.c.activate(0, item["receipt_hash"])
        with self.assertRaises(UserError):
            self.c.verdict(0, "0" * 64, "alpha")
        with self.assertRaises(UserError):
            self.c.verdict(0, certificate, "gamma")

        self.open()
        self.assertEqual(self.c.cancel(1), "CANCELLED")
        with self.assertRaises(UserError):
            self.assess(1)
        with self.assertRaises(UserError):
            self.c.cancel(1)

    # 8 ---------------------------------------------------------------------
    def test_receipt_binding_and_semantic_disagreement(self):
        self.open()
        self.r.mutate = lambda value: {**value, "inspected_bytes": 1}
        with self.assertRaises(AssertionError):
            self.assess()
        self.assertEqual(self.c.get_case(0)["attempts"], 0)

        self.r.mutate = None
        self.r.second = {
            "ballots": [
                {"scores": [1, 10], "note": "n1"},
                {"scores": [8, 5], "note": "n2"},
                {"scores": [7, 3], "note": "n3"},
            ],
            "caveat": "NONE",
        }
        with self.assertRaises(AssertionError):
            self.assess()
        self.assertEqual(self.c.get_case(0)["attempts"], 0)
        self.assertEqual(self.c.get_case(0)["status"], "OPEN")

    # 9 ---------------------------------------------------------------------
    def test_complete_prompt_and_input_guards(self):
        self.open()
        result = self.assess()
        prompt = self.r.prompts[0]
        self.assertEqual(result["inspected_bytes"], len(prompt.encode("utf-8")))
        self.assertFalse(result["truncated"])
        self.assertIn("exactly 3 objects", prompt)
        self.assertIn('"key":"alpha"', prompt)
        self.assertIn("INPUT=", prompt)
        self.assertEqual(result["prompt_hash"], self.m.digest(prompt))

        with self.assertRaises(UserError):
            self.c.open_case("p", "q", json.dumps([{"key": "only", "label": "One"}]))
        with self.assertRaises(UserError):
            self.c.open_case("p", "q", json.dumps(
                [{"key": "same", "label": "One"}, {"key": "same", "label": "Two"}]))
        with self.assertRaises(UserError):
            self.c.open_case("p", " ", json.dumps(self.options))
        with self.assertRaises(UserError):
            self.c.get_case(9)

    # 10 ----------------------------------------------------------------------
    def test_verdict_requires_active_certificate(self):
        self.open()
        self.assess()
        with self.assertRaises(UserError):
            self.c.verdict(0, "0" * 64, "alpha")
        item = self.c.get_case(0)
        certificate = self.c.activate(0, item["receipt_hash"])
        self.assertEqual(self.c.get_attempt(0, 1)["decision"], "CERTIFIED")
        with self.assertRaises(UserError):
            self.c.get_attempt(0, 5)
        self.assertEqual(self.c.verdict(0, certificate, "alpha")["winner"], "alpha")


if __name__ == "__main__":
    unittest.main(verbosity=2)
