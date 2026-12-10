"""Compare the inputs recorded for a benchmark run."""


RUN_INPUT_FIELDS = ("benchmark", "model", "pack", "mode", "pack_revision", "image_sha256")


def same_run_inputs(previous, expected):
    return all(previous.get(key) == expected[key] for key in RUN_INPUT_FIELDS)
