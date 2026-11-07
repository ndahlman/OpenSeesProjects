import json
import math

import pytest

from analysis_openseespy import run_opensees_locally
from parametric_apartment_building_example import create_apartment_building_input


def test_apartment_building_mesh_and_parameters(tmp_path):
	model = create_apartment_building_input(
		tmp_path / "apartment_input.json",
		story_height=3.2,
		number_of_stories=3,
		building_width=12.0,
		building_depth=10.0,
		core_width=4.0,
		core_depth=4.0,
		bay_spacing=4.0,
		shell_mesh_size=1.5,
	)
	parameters = model["building_parameters"]
	nodes_by_number = {
		node["node_number"]: (
			node["x_coordinate"],
			node["y_coordinate"],
			node["z_coordinate"],
		)
		for node in model["nodes"]
	}

	assert parameters["story_height"] == 3.2
	assert parameters["number_of_stories"] == 3
	assert math.isclose(max(point[2] for point in nodes_by_number.values()), 9.6)
	assert len(model["shell_elements"]) > 0
	assert len(model["frame_elements"]) > 0
	frame_node_numbers = {
		node_number
		for element in model["frame_elements"]
		for node_number in (element["start_node_number"], element["end_node_number"])
	}
	shell_node_numbers = {
		node_number
		for element in model["shell_elements"]
		for node_number in element["node_numbers"]
	}
	assert frame_node_numbers & shell_node_numbers
	assert any(
		len(
			{
				nodes_by_number[node_number][2]
				for node_number in element["node_numbers"]
			}
		)
		> 1
		for element in model["shell_elements"]
	)
	assert {
		element["cross_section_number"] for element in model["frame_elements"]
	} == {1, 2}
	assert math.isclose(
		sum(load["Fz"] for load in model["load_cases"][1]["nodal_loads"]),
		-2000.0 * 12.0 * 10.0 * 3,
	)
	assert all(
		math.dist(
			nodes_by_number[start_node],
			nodes_by_number[end_node],
		)
		<= parameters["shell_mesh_size"] + 1e-10
		for element in model["shell_elements"]
		for start_node, end_node in zip(
			element["node_numbers"],
			element["node_numbers"][1:] + element["node_numbers"][:1],
		)
	)
	assert all(
		support["node_number"] in nodes_by_number
		for support in model["nodal_supports"]
	)
	assert json.loads((tmp_path / "apartment_input.json").read_text()) == model


def test_apartment_building_runs_open_sees(tmp_path):
	input_path = tmp_path / "apartment_input.json"
	output_path = tmp_path / "apartment_output.json"
	model = create_apartment_building_input(
		input_path,
		number_of_stories=2,
		building_width=8.0,
		building_depth=8.0,
		core_width=3.0,
		core_depth=3.0,
		bay_spacing=4.0,
		shell_mesh_size=2.0,
	)

	run_opensees_locally(str(input_path), str(output_path))
	results = json.loads(output_path.read_text(encoding="utf-8"))

	assert set(results) == {"Dead load", "Live load"}
	for case_results in results.values():
		assert set(case_results["elements"]) == {
			str(element["element_number"])
			for element in model["frame_elements"] + model["shell_elements"]
		}
		assert any(
			abs(component) > 0
			for node in case_results["nodes"].values()
			for component in node["displacement"][:3]
		)
		assert all(
			math.isfinite(value)
			for node in case_results["nodes"].values()
			for value in node["displacement"] + node["reaction"]
		)


def test_apartment_building_rejects_invalid_geometry(tmp_path):
	for parameters in (
		{"number_of_stories": 0},
		{"story_height": 0},
		{"core_width": 24.0},
		{"shell_mesh_size": math.inf},
	):
		with pytest.raises(ValueError):
			create_apartment_building_input(
				tmp_path / "invalid_apartment.json", **parameters
			)
