# 3d fea tower truss example using OpenSeesPy



# Parametric inputs for the tower truss example
number_of_legs = 3
number_of_divisions = 5
total_height = 15.0  # Total height of the tower in meters
width_at_base = 2.0  # Width of the tower at the base in meters
width_at_top = 2.0  # Width of the tower at the top in meters   
maximum_member_segment_length = 0.5  # Maximum generated element length in meters

# Same cross-sectional properties for all truss members
cross_section_area = 0.02  # Cross-sectional area of the truss members in square meters
moment_of_inertia_z = 1e-5  # Moment of inertia of the truss members in meters^4
moment_of_inertia_y = 1e-5  # Moment of inertia of the truss members in meters^4
torsional_constant = 1e-5  # Torsional constant of the truss members in meters^4
cross_section_type = "Elastic"

steel_density = 7850.0  # Density of steel in kg/m^3
steel_E_modulus = 210e9  # Young's modulus of steel in Pascals
steel_G_modulus = 81e9  # Shear modulus of steel in Pascals

# constant loading along the height of the tower
uniform_load = -1000.0  # Uniform load in Newtons per meter applied along the height of the tower
include_self_weight = False # Include self-weight of the truss members in the analysis
name_of_load_case = "Load Case 1"  # Name of the load case

# creating input json file for the tower truss example

import json
import math
from pathlib import Path


def create_tower_truss_input(output_path: Path | None = None):
	nodes = []
	node_numbers_by_level = []

	for division in range(number_of_divisions + 1):
		level_fraction = division / number_of_divisions
		z_coordinate = total_height * level_fraction
		width = width_at_base + (width_at_top - width_at_base) * level_fraction
		level_nodes = []

		for leg in range(number_of_legs):
			angle = 2.0 * math.pi * leg / number_of_legs
			node_number = division * number_of_legs + leg + 1
			nodes.append(
				{
					"node_number": node_number,
					"x_coordinate": width * math.cos(angle),
					"y_coordinate": width * math.sin(angle),
					"z_coordinate": z_coordinate,
				}
			)
			level_nodes.append(node_number)

		node_numbers_by_level.append(level_nodes)

	frame_elements = []
	connection_constraints = []
	hinged_member_endpoints = []
	element_number = 1
	next_node_number = len(nodes) + 1
	nodes_by_number = {node["node_number"]: node for node in nodes}

	def add_hinged_joint_node(node_number):
		nonlocal next_node_number
		node = nodes_by_number[node_number]
		duplicate_node_number = next_node_number
		duplicate_node = {
			"node_number": duplicate_node_number,
			"x_coordinate": node["x_coordinate"],
			"y_coordinate": node["y_coordinate"],
			"z_coordinate": node["z_coordinate"],
		}
		nodes.append(duplicate_node)
		nodes_by_number[duplicate_node_number] = duplicate_node
		next_node_number += 1
		connection_constraints.append(
			{
				"retained_node": node_number,
				"constrained_node": duplicate_node_number,
				"type": "hinged",
			}
		)
		return duplicate_node_number

	def add_element(start_node_number, end_node_number, connection_type=None):
		nonlocal element_number, next_node_number
		start_node = nodes_by_number[start_node_number]
		end_node = nodes_by_number[end_node_number]
		vector = [
			end_node[coordinate] - start_node[coordinate]
			for coordinate in ("x_coordinate", "y_coordinate", "z_coordinate")
		]
		member_length = math.sqrt(sum(component**2 for component in vector))
		segment_count = max(1, math.ceil(member_length / maximum_member_segment_length))
		member_node_numbers = [start_node_number]

		for segment in range(1, segment_count):
			fraction = segment / segment_count
			node = {
				"node_number": next_node_number,
				"x_coordinate": start_node["x_coordinate"] + fraction * vector[0],
				"y_coordinate": start_node["y_coordinate"] + fraction * vector[1],
				"z_coordinate": start_node["z_coordinate"] + fraction * vector[2],
			}
			nodes.append(node)
			nodes_by_number[next_node_number] = node
			member_node_numbers.append(next_node_number)
			next_node_number += 1

		member_node_numbers.append(end_node_number)
		first_element_index = len(frame_elements)
		for segment_start, segment_end in zip(
			member_node_numbers, member_node_numbers[1:]
		):
			frame_elements.append(
				{
					"element_type": "elasticBeamColumn",
					"geometric_transformation_type": "Linear",
					"element_number": element_number,
					"start_node_number": segment_start,
					"end_node_number": segment_end,
					"cross_section_number": 1,
				}
			)
			element_number += 1
		if connection_type == "hinged":
			hinged_member_endpoints.append(
				(
					first_element_index,
					len(frame_elements) - 1,
					start_node_number,
					end_node_number,
				)
			)
		return member_node_numbers

	loaded_leg_node_numbers = []
	for division in range(number_of_divisions):
		lower_level = node_numbers_by_level[division]
		upper_level = node_numbers_by_level[division + 1]
		for leg in range(number_of_legs):
			member_node_numbers = add_element(lower_level[leg], upper_level[leg])
			if leg == 2:
				loaded_leg_node_numbers.extend(
					member_node_numbers[1:] if loaded_leg_node_numbers else member_node_numbers
				)
		for leg in range(number_of_legs):
			add_element(
				upper_level[leg],
				upper_level[(leg + 1) % number_of_legs],
				connection_type="hinged",
			)
			add_element(
				lower_level[leg],
				upper_level[(leg + 1) % number_of_legs],
				connection_type="hinged",
			)

	for (
		first_element_index,
		last_element_index,
		start_node_number,
		end_node_number,
	) in hinged_member_endpoints:
		duplicate_start_node = add_hinged_joint_node(start_node_number)
		duplicate_end_node = add_hinged_joint_node(end_node_number)
		frame_elements[first_element_index]["start_node_number"] = duplicate_start_node
		frame_elements[last_element_index]["end_node_number"] = duplicate_end_node

	load_by_node_number = {node_number: 0.0 for node_number in loaded_leg_node_numbers}
	for segment_start, segment_end in zip(
		loaded_leg_node_numbers, loaded_leg_node_numbers[1:]
	):
		start_node = nodes_by_number[segment_start]
		end_node = nodes_by_number[segment_end]
		segment_height = abs(end_node["z_coordinate"] - start_node["z_coordinate"])
		segment_load = uniform_load * segment_height / 2.0
		load_by_node_number[segment_start] += segment_load
		load_by_node_number[segment_end] += segment_load

	nodal_loads = [
		{
			"node_number": node_number,
			"Fx": load,
			"Fy": 0.0,
			"Fz": 0.0,
			"Mx": 0.0,
			"My": 0.0,
			"Mz": 0.0,
		}
		for node_number, load in load_by_node_number.items()
	]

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
				"rx": 0,
				"ry": 0,
				"rz": 1,
			}
			for node_number in node_numbers_by_level[0]
		],
		"frame_elements": frame_elements,
		"connections": {
			"presets": {
				"hinged": [1, 2, 3],
				"rigid": [1, 2, 3, 4, 5, 6],
			},
			"constraints": connection_constraints,
		},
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
			"tower_truss_example_opensees_input.json"
		)
	with output_path.open("w") as json_file:
		json.dump(input_data, json_file, indent=4)


if __name__ == "__main__":
	from analysis_openseespy import run_opensees_locally
	from visualize_opensees_results import visualize_results

	input_path = Path(__file__).with_name("tower_truss_example_opensees_input.json")
	output_path = Path(__file__).with_name("tower_truss_example_opensees_output.json")

	create_tower_truss_input()
	run_opensees_locally(
		str(input_path),
		str(output_path),
	)
	visualize_results(output_path)

