"""Run the unchanged offline archive worker from its canonical acceptance module."""

if __name__ == "__main__":
    import runpy

    runpy.run_module("tests.acceptance.archive_round5", run_name="__main__")
