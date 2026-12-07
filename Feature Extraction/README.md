driving-utilities


Install from this folder with

	pip install .

or, for an editable install,

	pip install -e .

The import name is `Driving`. The `cottoncandy` and `plotly` dependencies are optional extras (`pip install .[cloud,plotting]`). The `Eyetracking` and `scenesurfaces` packages used by `Driving.FeatureExtraction.ScreenCapture` and `Driving.FrameParsers.NormalsParser` are lab packages that are not on PyPI and must be installed separately.
