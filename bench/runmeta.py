"""Compare the inputs recorded for a benchmark run."""


OMNIDOCBENCH_NAMES = {"omnidocbench", "omnidocbench-v1.0"}
RUN_INPUT_FIELDS = ("benchmark", "model", "pack", "mode", "pack_revision", "image_sha256")


def same_run_inputs(previous, expected):
    if not all(previous.get(key) == expected[key] for key in RUN_INPUT_FIELDS):
        return False
    if previous.get("sample") != expected.get("sample"):
        return False
    # The CLI compares settings.json after resolving settings from the model.
    if "settings" in expected and previous.get("settings") != expected["settings"]:
        return False
    if expected["benchmark"] in OMNIDOCBENCH_NAMES:
        return (
            bool(expected.get("engine_commit"))
            and previous.get("engine_commit") == expected["engine_commit"]
        )
    return True
