"""Parametric reinforced-concrete apartment building example."""

import json
import math
from pathlib import Path
from typing import Any


def _validate_positive_finite(name: str, value: float) -> None:
	if (
		isinstance(value, bool)
		or not isinstance(value, (int, float))
		or not math.isfinite(value)
		or value <= 0
	):
		raise ValueError(f"{name} must be a positive finite number.")


def _rectangle_properties(width: float, depth: float) -> dict[str, float]:
	long_side = max(width, depth)
	short_side = min(width, depth)
	ratio = short_side / long_side
	return {
		"area": width * depth,
		"Jxx": short_side * long_side**3 * (1 / 3 - 0.21 * ratio * (1 - ratio**4 / 12)),
		"Iz": width * depth**3 / 12,
		"Iy": depth * width**3 / 12,
	}


def create_apartment_building_input(
	output_path: Path | None = None,
	*,
	story_height: float = 3.0,
	number_of_stories: int = 6,
	building_width: float = 24.0,
	building_depth: float = 18.0,
	core_width: float = 6.0,
	core_depth: float = 6.0,
	bay_spacing: float = 6.0,
	shell_mesh_size: float = 2.0,
	core_wall_thickness: float = 0.25,
	slab_thickness: float = 0.2,
	beam_width: float = 0.3,
	beam_depth: float = 0.5,
	column_width: float = 0.5,
	column_depth: float = 0.5,
) -> dict[str, Any]:
	"""Generate a meshed apartment tower model; dimensions are in metres."""
	if (
		isinstance(number_of_stories, bool)
		or not isinstance(number_of_stories, int)
		or number_of_stories < 1
	):
		raise ValueError("number_of_stories must be a positive integer.")

	dimensions = {
		"story_height": story_height,
		"building_width": building_width,
		"building_depth": building_depth,
		"core_width": core_width,
		"core_depth": core_depth,
		"bay_spacing": bay_spacing,
		"shell_mesh_size": shell_mesh_size,
		"core_wall_thickness": core_wall_thickness,
		"slab_thickness": slab_thickness,
		"beam_width": beam_width,
		"beam_depth": beam_depth,
		"column_width": column_width,
		"column_depth": column_depth,
	}
	for name, value in dimensions.items():
		_validate_positive_finite(name, value)
	if core_width >= building_width or core_depth >= building_depth:
		raise ValueError("The core dimensions must be smaller than the building plan.")

	core_x = ((building_width - core_width) / 2, (building_width + core_width) / 2)
	core_y = ((building_depth - core_depth) / 2, (building_depth + core_depth) / 2)

	def axis_coordinates(
		length: float, extra_coordinates: tuple[float, ...] = ()
	) -> list[float]:
		bay_count = max(1, math.ceil(length / bay_spacing))
		anchors = sorted(
			{0.0, length, *extra_coordinates}
			| {length * index / bay_count for index in range(1, bay_count)}
		)
		coordinates = [anchors[0]]
		for start, end in zip(anchors, anchors[1:]):
			divisions = max(1, math.ceil((end - start) / shell_mesh_size))
			coordinates.extend(
				start + (end - start) * index / divisions
				for index in range(1, divisions + 1)
			)
		return coordinates

	x_coordinates = axis_coordinates(building_width, core_x)
	y_coordinates = axis_coordinates(building_depth, core_y)
	frame_x = sorted(
		{0.0, building_width, *core_x}
		| {
			building_width * index / max(1, math.ceil(building_width / bay_spacing))
			for index in range(
				1, max(1, math.ceil(building_width / bay_spacing))
			)
		}
	)
	frame_y = sorted(
		{0.0, building_depth, *core_y}
		| {
			building_depth * index / max(1, math.ceil(building_depth / bay_spacing))
			for index in range(
				1, max(1, math.ceil(building_depth / bay_spacing))
			)
		}
	)

	nodes: list[dict[str, float | int]] = []
	node_by_coordinate: dict[tuple[float, float, float], int] = {}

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

	shell_elements: list[dict[str, Any]] = []
	frame_elements: list[dict[str, int | str]] = []
	floor_nodal_loads: dict[int, float] = {}
	floor_live_load_pressure = -2000.0
	next_element_number = 1

	def add_shell(
		node_numbers: list[int], thickness: float, *, floor: bool = False
	) -> None:
		nonlocal next_element_number
		shell_elements.append(
			{
				"element_type": "ShellMITC4",
				"element_number": next_element_number,
				"node_numbers": node_numbers,
				"material_number": 1,
				"thickness": thickness,
			}
		)
		if floor:
			corners = [
				(
					nodes[node_number - 1]["x_coordinate"],
					nodes[node_number - 1]["y_coordinate"],
				)
				for node_number in node_numbers
			]
			floor_area = math.dist(corners[0], corners[1]) * math.dist(
				corners[1], corners[2]
			)
			for node_number in node_numbers:
				floor_nodal_loads[node_number] = (
					floor_nodal_loads.get(node_number, 0.0)
					+ floor_live_load_pressure * floor_area / 4
				)
		next_element_number += 1

	def add_frame(start_node: int, end_node: int, section_number: int) -> None:
		nonlocal next_element_number
		frame_elements.append(
			{
				"element_type": "elasticBeamColumn",
				"element_number": next_element_number,
				"start_node_number": start_node,
				"end_node_number": end_node,
				"cross_section_number": section_number,
			}
		)
		next_element_number += 1

	story_levels = [story_height * story for story in range(number_of_stories + 1)]
	story_z_coordinates: list[list[float]] = []
	for lower, upper in zip(story_levels, story_levels[1:]):
		divisions = max(1, math.ceil(story_height / shell_mesh_size))
		story_z_coordinates.append(
			[
				lower + (upper - lower) * index / divisions
				for index in range(divisions + 1)
			]
		)

	for level in story_levels[1:]:
		for x0, x1 in zip(x_coordinates, x_coordinates[1:]):
			for y0, y1 in zip(y_coordinates, y_coordinates[1:]):
				add_shell(
					[
						add_node(x0, y0, level),
						add_node(x1, y0, level),
						add_node(x1, y1, level),
						add_node(x0, y1, level),
					],
					slab_thickness,
					floor=True,
				)

	for z_coordinates in story_z_coordinates:
		for y0, y1 in zip(y_coordinates, y_coordinates[1:]):
			if core_y[0] <= y0 and y1 <= core_y[1]:
				for lower_z, upper_z in zip(z_coordinates, z_coordinates[1:]):
					add_shell(
						[
							add_node(core_x[1], y0, lower_z),
							add_node(core_x[1], y1, lower_z),
							add_node(core_x[1], y1, upper_z),
							add_node(core_x[1], y0, upper_z),
						],
						core_wall_thickness,
					)
					add_shell(
						[
							add_node(core_x[0], y1, lower_z),
							add_node(core_x[0], y0, lower_z),
							add_node(core_x[0], y0, upper_z),
							add_node(core_x[0], y1, upper_z),
						],
						core_wall_thickness,
					)
		for x0, x1 in zip(x_coordinates, x_coordinates[1:]):
			if core_x[0] <= x0 and x1 <= core_x[1]:
				for lower_z, upper_z in zip(z_coordinates, z_coordinates[1:]):
					add_shell(
						[
							add_node(x0, core_y[0], lower_z),
							add_node(x1, core_y[0], lower_z),
							add_node(x1, core_y[0], upper_z),
							add_node(x0, core_y[0], upper_z),
						],
						core_wall_thickness,
					)
					add_shell(
						[
							add_node(x1, core_y[1], lower_z),
							add_node(x0, core_y[1], lower_z),
							add_node(x0, core_y[1], upper_z),
							add_node(x1, core_y[1], upper_z),
						],
						core_wall_thickness,
					)

	for x in frame_x:
		for y in frame_y:
			inside_core = core_x[0] < x < core_x[1] and core_y[0] < y < core_y[1]
			if inside_core:
				continue
			for lower, upper in zip(story_levels, story_levels[1:]):
				add_frame(
					add_node(x, y, lower),
					add_node(x, y, upper),
					section_number=1,
				)

	for level in story_levels[1:]:
		for y in frame_y:
			for x0, x1 in zip(frame_x, frame_x[1:]):
				mid_x = (x0 + x1) / 2
				if core_x[0] < mid_x < core_x[1] and core_y[0] < y < core_y[1]:
					continue
				add_frame(
					add_node(x0, y, level),
					add_node(x1, y, level),
					section_number=2,
				)
		for x in frame_x:
			for y0, y1 in zip(frame_y, frame_y[1:]):
				mid_y = (y0 + y1) / 2
				if core_x[0] < x < core_x[1] and core_y[0] < mid_y < core_y[1]:
					continue
				add_frame(
					add_node(x, y0, level),
					add_node(x, y1, level),
					section_number=2,
				)

	frame_node_numbers = {
		node_number
		for element in frame_elements
		for node_number in (element["start_node_number"], element["end_node_number"])
	}
	shell_node_numbers = {
		node_number
		for element in shell_elements
		for node_number in element["node_numbers"]
	}
	supported_node_numbers = sorted(
		node_number
		for node_number in frame_node_numbers | shell_node_numbers
		if math.isclose(
			nodes[node_number - 1]["z_coordinate"], 0.0, abs_tol=1e-10
		)
	)

	input_data: dict[str, Any] = {
		"building_parameters": {
			"number_of_stories": number_of_stories,
			**dimensions,
		},
		"shell_mesh_size": shell_mesh_size,
		"cross_sections": {
			"1": {
				"cross_section_type": "Elastic",
				"material_number": 1,
				"section_number": 1,
				**_rectangle_properties(column_width, column_depth),
			},
			"2": {
				"cross_section_type": "Elastic",
				"material_number": 1,
				"section_number": 2,
				**_rectangle_properties(beam_width, beam_depth),
			},
		},
		"materials": {
			"1": {
				"material_number": 1,
				"E_modulus": 30e9,
				"G_modulus": 12.5e9,
				"density": 2500.0,
			}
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
				"node_number": node_number,
				"ux": 1,
				"uy": 1,
				"uz": 1,
				"rx": 1,
				"ry": 1,
				"rz": 1,
			}
			for node_number in supported_node_numbers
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
				"shell_loads": [],
			},
			{
				"load_case_number": 2,
				"description": "Live load",
				"include_self_weight": False,
				"nodal_loads": [
					{
						"node_number": node_number,
						"Fx": 0.0,
						"Fy": 0.0,
						"Fz": force,
						"Mx": 0.0,
						"My": 0.0,
						"Mz": 0.0,
					}
					for node_number, force in sorted(floor_nodal_loads.items())
				],
				"shell_loads": [],
			},
		],
	}

	if output_path is None:
		output_path = Path(__file__).with_name(
			"parametric_apartment_building_example_opensees_input.json"
		)
	with output_path.open("w", encoding="utf-8") as json_file:
		json.dump(input_data, json_file, indent=4)
	return input_data


if __name__ == "__main__":
	from analysis_openseespy import run_opensees_locally
	from visualize_opensees_results import visualize_results

	input_path = Path(__file__).with_name(
		"parametric_apartment_building_example_opensees_input.json"
	)
	output_path = Path(__file__).with_name(
		"parametric_apartment_building_example_opensees_output.json"
	)

	create_apartment_building_input(input_path)
	run_opensees_locally(str(input_path), str(output_path))
	visualize_results(output_path, input_path)
