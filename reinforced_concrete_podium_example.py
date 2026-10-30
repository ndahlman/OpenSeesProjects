"""Mixed reinforced-concrete shell and concrete/steel frame podium example."""

import json
import math
from pathlib import Path
from typing import Any


def create_podium_input(
	output_path: Path | None = None, mesh_size: float = 0.25
) -> dict[str, Any]:
	"""Write a podium model using shell mesh spacing in metres."""
	if (
		isinstance(mesh_size, bool)
		or not isinstance(mesh_size, (int, float))
		or not math.isfinite(mesh_size)
		or mesh_size <= 0
	):
		raise ValueError("mesh_size must be a positive finite number.")

	nodes = []
	node_by_coordinate = {}

	def add_node(x: float, y: float, z: float) -> int:
		key = (round(x, 10), round(y, 10), round(z, 10))
		if key not in node_by_coordinate:
			node_number = len(nodes) + 1
			node_by_coordinate[key] = node_number
			nodes.append(
				{
					"node_number": node_number,
					"x_coordinate": x,
					"y_coordinate": y,
					"z_coordinate": z,
				}
			)
		return node_by_coordinate[key]

	x_coordinates = (0.0, 3.0, 6.0)
	y_coordinates = (0.0, 2.0, 4.0)
	level_heights = (0.0, 3.0, 6.0)
	nodes_by_level = {
		height: {
			(x, y): add_node(x, y, height)
			for x in x_coordinates
			for y in y_coordinates
		}
		for height in level_heights
	}

	frame_elements = []
	shell_elements = []
	next_element_number = 1

	def add_frame(start_node: int, end_node: int, section_number: int) -> int:
		nonlocal next_element_number
		element_number = next_element_number
		next_element_number += 1
		frame_elements.append(
			{
				"element_type": "elasticBeamColumn",
				"element_number": element_number,
				"start_node_number": start_node,
				"end_node_number": end_node,
				"cross_section_number": section_number,
			}
		)
		return element_number

	def add_shell(
		node_tags: list[int], material_number: int, thickness: float
	) -> list[int]:
		nonlocal next_element_number
		corners = [
			(
				nodes[node_tag - 1]["x_coordinate"],
				nodes[node_tag - 1]["y_coordinate"],
				nodes[node_tag - 1]["z_coordinate"],
			)
			for node_tag in node_tags
		]

		def edge_length(start: tuple[float, ...], end: tuple[float, ...]) -> float:
			return math.dist(start, end)

		u_divisions = max(
			math.ceil(edge_length(corners[0], corners[1]) / mesh_size),
			math.ceil(edge_length(corners[3], corners[2]) / mesh_size),
		)
		v_divisions = max(
			math.ceil(edge_length(corners[1], corners[2]) / mesh_size),
			math.ceil(edge_length(corners[0], corners[3]) / mesh_size),
		)

		mesh_nodes = []
		for v_index in range(v_divisions + 1):
			v = v_index / v_divisions
			row = []
			for u_index in range(u_divisions + 1):
				u = u_index / u_divisions
				point = tuple(
					(1 - u) * (1 - v) * corners[0][axis]
					+ u * (1 - v) * corners[1][axis]
					+ u * v * corners[2][axis]
					+ (1 - u) * v * corners[3][axis]
					for axis in range(3)
				)
				row.append(add_node(*point))
			mesh_nodes.append(row)

		element_numbers = []
		for v_index in range(v_divisions):
			for u_index in range(u_divisions):
				element_number = next_element_number
				next_element_number += 1
				shell_elements.append(
					{
						"element_type": "ShellMITC4",
						"element_number": element_number,
						"node_numbers": [
							mesh_nodes[v_index][u_index],
							mesh_nodes[v_index][u_index + 1],
							mesh_nodes[v_index + 1][u_index + 1],
							mesh_nodes[v_index + 1][u_index],
						],
						"material_number": material_number,
						"thickness": thickness,
					}
				)
				element_numbers.append(element_number)
		return element_numbers

	floor_shells = []
	for height in level_heights[1:]:
		level_nodes = nodes_by_level[height]
		for x_index in range(len(x_coordinates) - 1):
			for y_index in range(len(y_coordinates) - 1):
				x0, x1 = x_coordinates[x_index : x_index + 2]
				y0, y1 = y_coordinates[y_index : y_index + 2]
				floor_shells.extend(
					add_shell(
						[
							level_nodes[(x0, y0)],
							level_nodes[(x1, y0)],
							level_nodes[(x1, y1)],
							level_nodes[(x0, y1)],
						],
						material_number=1,
						thickness=0.2,
					)
				)

	for lower_height, upper_height in zip(level_heights, level_heights[1:]):
		lower_nodes = nodes_by_level[lower_height]
		upper_nodes = nodes_by_level[upper_height]
		for x0, x1 in zip(x_coordinates, x_coordinates[1:]):
			add_shell(
				[
					lower_nodes[(x0, 0.0)],
					lower_nodes[(x1, 0.0)],
					upper_nodes[(x1, 0.0)],
					upper_nodes[(x0, 0.0)],
				],
				material_number=1,
				thickness=0.25,
			)

	for x in (0.0, 6.0):
		for y in (0.0, 4.0):
			section_number = 1 if y == 0.0 else 2
			for lower_height, upper_height in zip(
				level_heights, level_heights[1:]
			):
				add_frame(
					nodes_by_level[lower_height][(x, y)],
					nodes_by_level[upper_height][(x, y)],
					section_number,
				)

	front_steel_beams = []
	for height in level_heights[1:]:
		level_nodes = nodes_by_level[height]
		for x0, x1 in zip(x_coordinates, x_coordinates[1:]):
			front_steel_beams.append(
				add_frame(
					level_nodes[(x0, 4.0)],
					level_nodes[(x1, 4.0)],
					section_number=2,
				)
			)
		for y0, y1 in zip(y_coordinates, y_coordinates[1:]):
			for x in (0.0, 6.0):
				add_frame(
					level_nodes[(x, y0)],
					level_nodes[(x, y1)],
					section_number=1,
				)
		for x0, x1 in zip(x_coordinates, x_coordinates[1:]):
			add_frame(
				level_nodes[(x0, 0.0)],
				level_nodes[(x1, 0.0)],
				section_number=1,
			)

	original_frame_elements = frame_elements
	frame_elements = []
	frame_segments_by_original = {}
	for original_element in original_frame_elements:
		start_node = next(
			node
			for node in nodes
			if node["node_number"] == original_element["start_node_number"]
		)
		end_node = next(
			node
			for node in nodes
			if node["node_number"] == original_element["end_node_number"]
		)
		start = tuple(
			start_node[coordinate]
			for coordinate in ("x_coordinate", "y_coordinate", "z_coordinate")
		)
		end = tuple(
			end_node[coordinate]
			for coordinate in ("x_coordinate", "y_coordinate", "z_coordinate")
		)
		direction = tuple(end[axis] - start[axis] for axis in range(3))
		length_squared = sum(component**2 for component in direction)
		split_points = []
		for node in nodes:
			point = tuple(
				node[coordinate]
				for coordinate in ("x_coordinate", "y_coordinate", "z_coordinate")
			)
			fraction = sum(
				(point[axis] - start[axis]) * direction[axis]
				for axis in range(3)
			) / length_squared
			projection = tuple(
				start[axis] + fraction * direction[axis] for axis in range(3)
			)
			if (
				0 < fraction < 1
				and math.dist(point, projection) <= 1e-8
			):
				split_points.append((fraction, node["node_number"]))

		ordered_nodes = [
			original_element["start_node_number"],
			*(node_number for _, node_number in sorted(split_points)),
			original_element["end_node_number"],
		]
		segment_numbers = []
		for segment_index, (segment_start, segment_end) in enumerate(
			zip(ordered_nodes, ordered_nodes[1:])
		):
			if segment_index == 0:
				element_number = original_element["element_number"]
			else:
				element_number = next_element_number
				next_element_number += 1
			frame_elements.append(
				{
					**original_element,
					"element_number": element_number,
					"start_node_number": segment_start,
					"end_node_number": segment_end,
				}
			)
			segment_numbers.append(element_number)
		frame_segments_by_original[
			original_element["element_number"]
		] = segment_numbers

	loaded_front_steel_beams = frame_segments_by_original[
		front_steel_beams[0]
	]

	connected_node_numbers = {
		node_number
		for element in frame_elements
		for node_number in (
			element["start_node_number"],
			element["end_node_number"],
		)
	}
	connected_node_numbers.update(
		node_number
		for element in shell_elements
		for node_number in element["node_numbers"]
	)
	nodes = [
		node for node in nodes if node["node_number"] in connected_node_numbers
	]

	input_data = {
		"shell_mesh_size": mesh_size,
		"cross_sections": {
			"1": {
				"cross_section_type": "Elastic",
				"material_number": 1,
				"section_number": 1,
				"area": 0.09,
				"Jxx": 0.001,
				"Iz": 0.000675,
				"Iy": 0.000675,
			},
			"2": {
				"cross_section_type": "Elastic",
				"material_number": 2,
				"section_number": 2,
				"area": 0.012,
				"Jxx": 0.0001,
				"Iz": 0.00008,
				"Iy": 0.00008,
			},
		},
		"materials": {
			"1": {
				"material_number": 1,
				"E_modulus": 30e9,
				"G_modulus": 12.5e9,
				"density": 2500.0,
			},
			"2": {
				"material_number": 2,
				"E_modulus": 210e9,
				"G_modulus": 81e9,
				"density": 7850.0,
			},
		},
		"shell_materials": {
			"1": {
				"material_number": 1,
				"concrete_grade": "C30/37",
				"poisson_ratio": 0.2,
				"density": 2500.0,
				"reinforcement": {
					"steel_E_modulus": 200e9,
					"ratio_x": 0.002,
					"ratio_y": 0.002,
				},
			}
		},
		"nodes": nodes,
		"nodal_supports": [
			{
				"node_number": nodes_by_level[0.0][(x, 0.0)],
				"ux": 1,
				"uy": 1,
				"uz": 1,
				"rx": 1,
				"ry": 1,
				"rz": 1,
			}
			for x in x_coordinates
		]
		+ [
			{
				"node_number": nodes_by_level[0.0][(x, 4.0)],
				"ux": 1,
				"uy": 1,
				"uz": 1,
				"rx": 1,
				"ry": 1,
				"rz": 1,
			}
			for x in (0.0, 6.0)
		],
		"frame_elements": frame_elements,
		"shell_elements": shell_elements,
		"connections": {"presets": {}, "constraints": []},
		"load_cases": [
			{
				"load_case_number": 1,
				"description": "Dead load",
				"include_self_weight": True,
				"nodal_loads": [],
				"shell_loads": [
					{"element_number": element_number, "pressure": -1000.0}
					for element_number in floor_shells
				],
			},
			{
				"load_case_number": 2,
				"description": "Live load",
				"include_self_weight": False,
				"nodal_loads": [],
				"frame_loads": [
					{
						"element_number": element_number,
						"Wy": 0.0,
						"Wz": -500.0,
						"Wx": 0.0,
					}
					for element_number in loaded_front_steel_beams
				],
				"shell_loads": [
					{"element_number": element_number, "pressure": -2000.0}
					for element_number in floor_shells
				],
			},
		],
	}

	if output_path is None:
		output_path = Path(__file__).with_name(
			"reinforced_concrete_podium_example_opensees_input.json"
		)
	with output_path.open("w", encoding="utf-8") as json_file:
		json.dump(input_data, json_file, indent=4)
	return input_data


if __name__ == "__main__":
	from analysis_openseespy import run_opensees_locally
	from visualize_opensees_results import visualize_results

	input_path = Path(__file__).with_name(
		"reinforced_concrete_podium_example_opensees_input.json"
	)
	output_path = Path(__file__).with_name(
		"reinforced_concrete_podium_example_opensees_output.json"
	)

	create_podium_input(input_path)
	run_opensees_locally(str(input_path), str(output_path))
	visualize_results(output_path, input_path)
