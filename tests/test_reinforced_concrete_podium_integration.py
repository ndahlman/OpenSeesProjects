import json
import math

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.axes3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection

from analysis_openseespy import run_opensees_locally
from reinforced_concrete_podium_example import create_podium_input
from shell_elements import ReinforcedConcreteShellMaterial
from visualize_opensees_results import visualize_results


def test_reinforced_concrete_shell_material_homogenizes_reinforcement():
	material = ReinforcedConcreteShellMaterial.from_input(
		{
			"concrete_grade": "C30/37",
			"reinforcement": {
				"steel_E_modulus": 200e9,
				"ratio_x": 0.002,
				"ratio_y": 0.004,
			},
		}
	)
	concrete_modulus = 22e9 * ((30 + 8) / 10) ** 0.3
	average_reinforcement_ratio = (0.002 + 0.004) / 2

	assert math.isclose(material.concrete_E_modulus, concrete_modulus)
	assert math.isclose(
		material.effective_E_modulus,
		(1 - average_reinforcement_ratio) * concrete_modulus
		+ average_reinforcement_ratio * 200e9,
	)
	assert material.effective_E_modulus > material.concrete_E_modulus


def test_podium_shell_mesh_respects_requested_spacing(tmp_path):
	model = create_podium_input(tmp_path / "podium_input.json", mesh_size=0.5)
	nodes_by_number = {
		node["node_number"]: (
			node["x_coordinate"],
			node["y_coordinate"],
			node["z_coordinate"],
		)
		for node in model["nodes"]
	}

	assert model["shell_mesh_size"] == 0.5
	assert len(model["shell_elements"]) > 8
	assert all(
		math.dist(
			nodes_by_number[start_node],
			nodes_by_number[end_node],
		)
		<= 0.5 + 1e-10
		for element in model["shell_elements"]
		for start_node, end_node in zip(
			element["node_numbers"],
			element["node_numbers"][1:] + element["node_numbers"][:1],
		)
	)
	assert len(model["load_cases"][1]["frame_loads"]) == 6


def test_podium_shell_frame_analysis_and_visualization(tmp_path, monkeypatch):
	input_path = tmp_path / "podium_input.json"
	output_path = tmp_path / "podium_output.json"

	model = create_podium_input(input_path)
	run_opensees_locally(str(input_path), str(output_path))
	results = json.loads(output_path.read_text(encoding="utf-8"))

	assert model["shell_mesh_size"] == 0.25
	assert set(results) == {"Dead load", "Live load"}
	assert len(model["shell_elements"]) >= 8
	assert len(model["frame_elements"]) >= 12
	assert {section["material_number"] for section in model["cross_sections"].values()} == {
		1,
		2,
	}

	expected_element_ids = {
		str(element["element_number"])
		for element in model["frame_elements"] + model["shell_elements"]
	}
	for case_results in results.values():
		assert set(case_results["elements"]) == expected_element_ids
		assert any(
			abs(component) > 0
			for node in case_results["nodes"].values()
			for component in node["displacement"][:3]
		)
		for node in case_results["nodes"].values():
			assert all(
				math.isfinite(value)
				for values in (node["displacement"], node["reaction"])
				for value in values
			)
		for element in case_results["elements"].values():
			assert element["nodes"]
			assert all(math.isfinite(force) for force in element["forces"])
		for shell in model["shell_elements"]:
			shell_results = case_results["elements"][str(shell["element_number"])]
			assert shell_results["element_type"] == "ShellMITC4"
			assert len(shell_results["forces"]) == 24
			assert len(shell_results["section_resultants"]) == 32
			assert all(
				math.isfinite(resultant)
				for resultant in shell_results["section_resultants"]
			)

	shown_figures = []
	monkeypatch.setattr(plt, "show", lambda: shown_figures.append(plt.gcf()))
	visualize_results(output_path, input_path)

	assert len(shown_figures) == 1
	figure = shown_figures[0]
	try:
		axes = [axis for axis in figure.axes if isinstance(axis, Axes3D)]
		assert len(axes) == 2
		for axis in axes:
			assert axis.get_title() in results
			expected_shell_loads = next(
				load_case["shell_loads"]
				for load_case in model["load_cases"]
				if load_case["description"] == axis.get_title()
			)
			shell_pressure_arrows = [
				collection
				for collection in axis.collections
				if collection.get_gid()
				and collection.get_gid().startswith("shell-pressure-")
			]
			assert len(shell_pressure_arrows) == len(expected_shell_loads)
			assert all(arrow.get_visible() for arrow in shell_pressure_arrows)
			shell_surfaces = [
				collection
				for collection in axis.collections
				if isinstance(collection, Poly3DCollection)
			]
			assert len(shell_surfaces) == 2
			assert sum(
				collection.get_visible() for collection in shell_surfaces
			) == 1
			assert sum(
				isinstance(collection, Line3DCollection)
				for collection in axis.collections
			) >= 2
			figure.canvas.draw()
			assert sum(
				len(collection.get_paths()) for collection in shell_surfaces
			) == len(
				model["shell_elements"]
			)
	finally:
		plt.close(figure)
