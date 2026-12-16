"""Compare the inputs recorded for a benchmark run."""


OMNIDOCBENCH_GENERATION_VERSION = {
    "omnidocbench": "v1.6",
    "omnidocbench-v1.0": "v1.0",
    "omnidocbench-v1.5": "v1.5",
}
OMNIDOCBENCH_NAMES = OMNIDOCBENCH_GENERATION_VERSION.keys()
OMNIDOCBENCH_CODE_FIELDS = ("engine_commit", "code_tree")
RUN_INPUT_FIELDS = ("benchmark", "model", "pack", "mode", "pack_revision", "image_sha256")


def same_run_inputs(previous, expected):
    if not all(previous.get(key) == expected[key] for key in RUN_INPUT_FIELDS):
        return False
    if "executable_sha256" in expected and any(
        previous.get(key) != expected[key] for key in ("executable_sha256", "engine_commit")
    ):
        return False
    if previous.get("sample") != expected.get("sample"):
        return False
    # The CLI compares settings.json after resolving settings from the model.
    if "settings" in expected and previous.get("settings") != expected["settings"]:
        return False
    if expected["benchmark"] in OMNIDOCBENCH_NAMES and "executable_sha256" not in expected:
        # The decoder is the engine plus this repository's Swift code: a resume needs both
        # the same engine commit and the same Sources/ and Package files (run.sh refuses
        # uncommitted changes there, so their git tree ids name what is built).
        return all(
            expected.get(key) and previous.get(key) == expected[key]
            for key in OMNIDOCBENCH_CODE_FIELDS
        )
    return True

def run_name(metadata):
    pack = metadata["pack"].rsplit("/", 1)[-1]
    name = f'{metadata["benchmark"]}.{metadata["model"]}.{pack}.{metadata["mode"]}'
    if metadata.get("sample") is not None:
        name += f'.sample{metadata["sample"]}'
    return f'{name}.{metadata["executable_sha256"][:8]}'
