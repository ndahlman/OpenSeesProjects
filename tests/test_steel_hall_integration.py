import json
import math

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.axes3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Line3DCollection

from analysis_openseespy import run_opensees_locally
from steel_hall_example_opensees import create_steel_hall_input
from visualize_opensees_results import visualize_results


def test_steel_hall_analysis_and_visualization(tmp_path, monkeypatch):
	input_path = tmp_path / "steel_hall_input.json"
	output_path = tmp_path / "steel_hall_output.json"

	create_steel_hall_input(input_path)
	run_opensees_locally(str(input_path), str(output_path))

	model = json.loads(input_path.read_text(encoding="utf-8"))
	results = json.loads(output_path.read_text(encoding="utf-8"))

	assert set(results) == {"Roof dead load"}
	case_results = results["Roof dead load"]
	assert set(case_results["nodes"]) == {
		str(node["node_number"]) for node in model["nodes"]
	}
	assert set(case_results["elements"]) == {
		str(element["element_number"]) for element in model["frame_elements"]
	}
	assert len(model["nodal_supports"]) == 2 * 4
	assert len(model["frame_elements"]) > len(model["nodes"])
	assert math.isclose(
		sum(load["Fz"] for load in model["load_cases"][0]["nodal_loads"]),
		-1500.0 * 18.0 * 20.0,
	)
	assert any(
		abs(component) > 0
		for node in case_results["nodes"].values()
		for component in node["displacement"][:3]
	)
	for node in case_results["nodes"].values():
		assert all(
			math.isfinite(value)
			for values in (node["displacement"], node["reaction"], node["coordinates"])
			for value in values
		)
	for element in case_results["elements"].values():
		assert len(element["forces"]) == 12
		assert all(math.isfinite(force) for force in element["forces"])

	shown_figures = []
	monkeypatch.setattr(plt, "show", lambda: shown_figures.append(plt.gcf()))
	visualize_results(output_path, input_path)

	assert len(shown_figures) == 1
	figure = shown_figures[0]
	try:
		axes = [axis for axis in figure.axes if isinstance(axis, Axes3D)]
		assert len(axes) == 1
		assert axes[0].get_title() == "Roof dead load"
		figure.canvas.draw()
		frame_collections = [
			collection
			for collection in axes[0].collections
			if isinstance(collection, Line3DCollection)
			and collection.get_visible()
		]
		assert max(len(collection.get_segments()) for collection in frame_collections) >= len(
			model["frame_elements"]
		)
	finally:
		plt.close(figure)
