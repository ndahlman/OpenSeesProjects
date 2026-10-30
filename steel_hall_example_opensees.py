"""3D steel hall example using OpenSeesPy."""

import json
from pathlib import Path


number_of_frames = 4
hall_length = 18.0
hall_span = 20.0
eaves_height = 6.0
roof_rise = 2.5
roof_divisions_per_slope = 3

cross_section_area = 0.02
moment_of_inertia_z = 1e-4
moment_of_inertia_y = 1e-4
torsional_constant = 1e-5
cross_section_type = "Elastic"

steel_density = 7850.0
steel_E_modulus = 210e9
steel_G_modulus = 81e9

roof_surface_load = 1500.0
include_self_weight = True
name_of_load_case = "Roof dead load"


def create_steel_hall_input(output_path: Path | None = None):
	nodes = []
	frame_elements = []
	next_node_number = 1
	next_element_number = 1
	number_of_roof_divisions = 2 * roof_divisions_per_slope
	frame_spacing = hall_length / (number_of_frames - 1)

	def add_node(x_coordinate, y_coordinate, z_coordinate):
		nonlocal next_node_number
		node_number = next_node_number
		next_node_number += 1
		nodes.append(
			{
				"node_number": node_number,
				"x_coordinate": x_coordinate,
				"y_coordinate": y_coordinate,
				"z_coordinate": z_coordinate,
			}
		)
		return node_number

	def add_element(start_node_number, end_node_number):
		nonlocal next_element_number
		frame_elements.append(
			{
				"element_type": "elasticBeamColumn",
				"geometric_transformation_type": "Linear",
				"element_number": next_element_number,
				"start_node_number": start_node_number,
				"end_node_number": end_node_number,
				"cross_section_number": 1,
			}
		)
		next_element_number += 1

	roof_nodes_by_frame = []
	base_nodes_by_frame = []
	for frame_index in range(number_of_frames):
		x_coordinate = frame_index * frame_spacing
		roof_nodes = []
		for roof_index in range(number_of_roof_divisions + 1):
			y_coordinate = (
				-hall_span / 2
				+ hall_span * roof_index / number_of_roof_divisions
			)
			height_fraction = 1 - abs(y_coordinate) / (hall_span / 2)
			roof_nodes.append(
				add_node(
					x_coordinate,
					y_coordinate,
					eaves_height + roof_rise * height_fraction,
				)
			)
		roof_nodes_by_frame.append(roof_nodes)

		base_nodes = [
			add_node(x_coordinate, y_coordinate, 0.0)
			for y_coordinate in (-hall_span / 2, hall_span / 2)
		]
		base_nodes_by_frame.append(base_nodes)

		add_element(base_nodes[0], roof_nodes[0])
		add_element(base_nodes[1], roof_nodes[-1])
		for start_node, end_node in zip(roof_nodes, roof_nodes[1:]):
			add_element(start_node, end_node)

	for frame_index in range(number_of_frames - 1):
		for roof_index in range(number_of_roof_divisions + 1):
			add_element(
				roof_nodes_by_frame[frame_index][roof_index],
				roof_nodes_by_frame[frame_index + 1][roof_index],
			)

	nodal_loads = []
	for frame_index, roof_nodes in enumerate(roof_nodes_by_frame):
		tributary_length = frame_spacing * (
			0.5 if frame_index in (0, number_of_frames - 1) else 1.0
		)
		for roof_index, node_number in enumerate(roof_nodes):
			tributary_width = hall_span / number_of_roof_divisions * (
				0.5 if roof_index in (0, number_of_roof_divisions) else 1.0
			)
			nodal_loads.append(
				{
					"node_number": node_number,
					"Fx": 0.0,
					"Fy": 0.0,
					"Fz": -roof_surface_load * tributary_length * tributary_width,
					"Mx": 0.0,
					"My": 0.0,
					"Mz": 0.0,
				}
			)

	input_data = {
		"cross_sections": {
			"1": {
				"cross_section_type": cross_section_type,
				"material_number": 1,
				"section_number": 1,
				"area": cross_section_area,
				"Jxx": torsional_constant,
				"Iz": moment_of_inertia_z,
				"Iy": moment_of_inertia_y,
			}
		},
		"materials": {
			"1": {
				"material_number": 1,
				"E_modulus": steel_E_modulus,
				"G_modulus": steel_G_modulus,
				"density": steel_density,
			}
		},
		"nodes": nodes,
		"nodal_supports": [
			{
				"node_number": node_number,
				"ux": 1,
				"uy": 1,
				"uz": 1,
				"rx": 1,
				"ry": 1,
				"rz": 1,
			}
			for base_nodes in base_nodes_by_frame
			for node_number in base_nodes
		],
		"frame_elements": frame_elements,
		"connections": {"presets": {}, "constraints": []},
		"load_cases": [
			{
				"load_case_number": 1,
				"description": name_of_load_case,
				"include_self_weight": include_self_weight,
				"nodal_loads": nodal_loads,
			}
		],
	}

	if output_path is None:
		output_path = Path(__file__).with_name(
			"steel_hall_example_opensees_input.json"
		)
	with output_path.open("w", encoding="utf-8") as json_file:
		json.dump(input_data, json_file, indent=4)


if __name__ == "__main__":
	from analysis_openseespy import run_opensees_locally
	from visualize_opensees_results import visualize_results

	input_path = Path(__file__).with_name("steel_hall_example_opensees_input.json")
	output_path = Path(__file__).with_name("steel_hall_example_opensees_output.json")

	create_steel_hall_input(input_path)
	run_opensees_locally(str(input_path), str(output_path))
	visualize_results(output_path, input_path)
