"""Visualize OpenSees nodes, frame members, and shell meshes from results."""

import argparse
import json
import math
from collections.abc import Callable
from pathlib import Path

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
from matplotlib.widgets import Button


def load_results(path: Path) -> dict:
	with path.open("r", encoding="utf-8") as json_file:
		return json.load(json_file)


def representative_element_forces(forces: list[float]) -> dict[str, float] | None:
	if len(forces) < 12:
		return None

	force_names = ("N", "V1", "V2", "M1", "M2", "M3")
	return {
		name: -1 * (forces[index] - forces[index + 6]) / 2
		for index, name in enumerate(force_names)
	}


def load_support_conditions(path: Path | None) -> dict[int, tuple[str, ...]]:
	if path is None:
		return {}

	input_data = load_results(path)
	dof_names = ("ux", "uy", "uz", "rx", "ry", "rz")
	return {
		support["node_number"]: tuple(
			dof_name for dof_name in dof_names if support.get(dof_name, 0)
		)
		for support in input_data.get("nodal_supports", [])
	}


def load_nodal_loads(path: Path | None, load_case_name: str) -> list[dict]:
	if path is None:
		return []

	input_data = load_results(path)
	for load_case in input_data.get("load_cases", []):
		if load_case.get("description") == load_case_name:
			return load_case.get("nodal_loads", [])
	return []


def load_shell_loads(path: Path | None, load_case_name: str) -> list[dict]:
	if path is None:
		return []

	input_data = load_results(path)
	for load_case in input_data.get("load_cases", []):
		if load_case.get("description") == load_case_name:
			return load_case.get("shell_loads", [])
	return []


def load_connection_constraints(path: Path | None) -> list[dict]:
	if path is None:
		return []

	input_data = load_results(path)
	connections = input_data.get("connections", {})
	presets = {
		"hinged": [1, 2, 3],
		"rigid": [1, 2, 3, 4, 5, 6],
	}
	presets.update(connections.get("presets", {}))
	dof_names = ("Ux", "Uy", "Uz", "Rx", "Ry", "Rz")
	constraints = []
	for connection in connections.get("constraints", []):
		normalized_connection = connection.copy()
		dofs = connection.get("dofs")
		if dofs is None:
			dofs = presets.get(connection.get("type"), [])
		normalized_connection["dofs"] = [
			dof_names[dof - 1]
			for dof in dofs
			if type(dof) is int and 1 <= dof <= len(dof_names)
		]
		constraints.append(normalized_connection)
	return constraints


def plot_load_case(
	axis,
	load_case_name: str,
	load_case: dict,
	support_conditions: dict[int, tuple[str, ...]],
	nodal_loads: list[dict] | None = None,
	connection_constraints: list[dict] | None = None,
	shell_loads: list[dict] | None = None,
) -> tuple[
	Callable[[bool], None],
	Callable[[bool], None],
	Callable[[bool], None],
	Callable[[bool], None],
]:
	nodes = load_case["nodes"]
	coordinates = {
		int(node_id): node_data["coordinates"]
		for node_id, node_data in nodes.items()
	}

	node_ids = sorted(coordinates)
	node_coordinates = [coordinates[node_id] for node_id in node_ids]
	node_scatter = axis.scatter(
		[point[0] for point in node_coordinates],
		[point[1] for point in node_coordinates],
		[point[2] for point in node_coordinates],
		color="tab:blue",
		s=14,
		depthshade=False,
		picker=True,
		label="Nodes",
	)
	coincident_node_ids = {}
	for node_id, coordinate in coordinates.items():
		coincident_node_ids.setdefault(tuple(coordinate), []).append(node_id)

	constraints_by_coordinate = {}
	connection_markers = []
	for connection in connection_constraints or []:
		retained_node = connection.get("retained_node")
		constrained_node = connection.get("constrained_node")
		if retained_node not in coordinates or constrained_node not in coordinates:
			continue
		start = coordinates[retained_node]
		end = coordinates[constrained_node]
		if tuple(start) != tuple(end):
			line = axis.plot(
				[start[0], end[0]],
				[start[1], end[1]],
				[start[2], end[2]],
				color="tab:purple",
				linestyle="--",
				linewidth=2,
				marker="o",
				markersize=4,
				picker=5,
				label=(
					"Equal-DOF connections"
					if not connection_markers
					else "_nolegend_"
				),
			)[0]
			midpoint = tuple((start[index] + end[index]) / 2 for index in range(3))
			connection_markers.append((line, [connection], midpoint))
			continue
		constraints_by_coordinate.setdefault(
			tuple(start), []
		).append(connection)

	for coordinate, connections in constraints_by_coordinate.items():
		marker = axis.scatter(
			[coordinate[0]],
			[coordinate[1]],
			[coordinate[2]],
			marker="D",
			facecolors="none",
			edgecolors="tab:purple",
			linewidths=2,
			s=150,
			depthshade=False,
			picker=True,
			label=(
				"Equal-DOF connections"
				if not connection_markers
				else "_nolegend_"
			),
		)
		connection_markers.append((marker, connections, coordinate))

	labeled_conditions = set()
	support_markers = []
	for node_id, restrained_dofs in support_conditions.items():
		if node_id not in coordinates or not restrained_dofs:
			continue

		x_coordinate, y_coordinate, z_coordinate = coordinates[node_id]
		is_fixed = len(restrained_dofs) == 6
		condition_label = (
			"Fixed support (ux, uy, uz, rx, ry, rz)"
			if is_fixed
			else f"Restrained: {', '.join(restrained_dofs)}"
		)
		support_marker = axis.scatter(
			[x_coordinate],
			[y_coordinate],
			[z_coordinate],
			marker="s" if is_fixed else "^",
			color="tab:orange",
			edgecolors="black",
			linewidths=1.2,
			s=120,
			depthshade=False,
			picker=True,
			label=(
				condition_label
				if restrained_dofs not in labeled_conditions
				else "_nolegend_"
			),
		)
		support_markers.append((support_marker, node_id))
		labeled_conditions.add(restrained_dofs)

	load_vectors = []
	load_definitions = (
		("Force", ("Fx", "Fy", "Fz"), "N", "tab:orange"),
		("Moment", ("Mx", "My", "Mz"), "N m", "tab:purple"),
	)
	load_magnitudes = {
		load_type: [
			math.sqrt(sum(load.get(component, 0) ** 2 for component in components))
			for load in nodal_loads or []
			if int(load["node_number"]) in coordinates
		]
		for load_type, components, _, _ in load_definitions
	}
	model_extent = max(
		max(point[index] for point in node_coordinates)
		- min(point[index] for point in node_coordinates)
		for index in range(3)
	)
	max_vector_length = model_extent * 0.12
	labeled_load_types = set()
	for load in nodal_loads or []:
		node_id = int(load["node_number"])
		if node_id not in coordinates:
			continue

		for load_type, components, units, color in load_definitions:
			component_values = [load.get(component, 0) for component in components]
			magnitude = math.sqrt(sum(value ** 2 for value in component_values))
			if magnitude == 0:
				continue

			max_magnitude = max(load_magnitudes[load_type], default=magnitude)
			vector_length = max_vector_length * magnitude / max_magnitude
			vector = axis.quiver(
				*coordinates[node_id],
				*(value / magnitude for value in component_values),
				length=vector_length,
				arrow_length_ratio=0.2,
				color=color,
				linewidth=2,
				label=(
					f"Nodal {load_type.lower()}"
					if load_type not in labeled_load_types
					else "_nolegend_"
				),
			)
			vector.set_picker(5)
			labeled_load_types.add(load_type)
			load_vectors.append(
				(vector, node_id, load_type, components, component_values, magnitude, units)
			)

	shell_load_vectors = []
	max_shell_pressure = max(
		(abs(load["pressure"]) for load in shell_loads or []),
		default=0,
	)
	for load in shell_loads or []:
		element_id = str(load["element_number"])
		element = load_case["elements"].get(element_id)
		if element is None:
			continue

		element_node_ids = [int(node_id) for node_id in element["nodes"]]
		if len(element_node_ids) < 3:
			continue
		points = [coordinates[node_id] for node_id in element_node_ids]
		edge_1 = [
			points[1][index] - points[0][index] for index in range(3)
		]
		edge_2 = [
			points[2][index] - points[0][index] for index in range(3)
		]
		normal = [
			edge_1[1] * edge_2[2] - edge_1[2] * edge_2[1],
			edge_1[2] * edge_2[0] - edge_1[0] * edge_2[2],
			edge_1[0] * edge_2[1] - edge_1[1] * edge_2[0],
		]
		normal_magnitude = math.sqrt(sum(component ** 2 for component in normal))
		if normal_magnitude == 0:
			raise ValueError(f"Shell element {element_id} has a degenerate surface.")

		pressure = load["pressure"]
		if pressure == 0:
			continue
		unit_normal = [component / normal_magnitude for component in normal]
		pressure_sign = 1 if pressure > 0 else -1
		direction = [component * pressure_sign for component in unit_normal]
		center = [
			sum(point[index] for point in points) / len(points)
			for index in range(3)
		]
		edge_lengths = [
			math.dist(points[index], points[(index + 1) % len(points)])
			for index in range(len(points))
		]
		vector_length = (
			0.5 * min(edge_lengths) * abs(pressure) / max_shell_pressure
		)
		arrow_origin = [
			center[index] + unit_normal[index] * vector_length * 0.04
			for index in range(3)
		]
		vector = axis.quiver(
			*arrow_origin,
			*direction,
			length=vector_length,
			arrow_length_ratio=0.25,
			color="tab:green",
			linewidth=1.5,
			label=(
				"Shell pressure"
				if not shell_load_vectors
				else "_nolegend_"
			),
		)
		vector.set_picker(5)
		vector.set_gid(f"shell-pressure-{element_id}")
		shell_load_vectors.append((vector, element_id, pressure, center))

	hover_label = axis.text(
		0, 0, 0, "", visible=False,
		bbox={"boxstyle": "round,pad=0.3", "fc": "white", "alpha": 0.9},
	)

	def node_motion_text(node_id: int) -> str:
		displacement = nodes[str(node_id)].get("displacement", [])
		translation_text = ""
		rotation_text = ""
		if len(displacement) >= 3:
			translation_text = (
				f"\nDisplacement: ux={displacement[0]:.6g}, "
				f"uy={displacement[1]:.6g}, uz={displacement[2]:.6g}"
			)
		if len(displacement) >= 6:
			rotation_text = (
				f"\nRotation: rx={displacement[3]:.6g}, "
				f"ry={displacement[4]:.6g}, rz={displacement[5]:.6g}"
			)
		return f"{translation_text}{rotation_text}"

	def show_node_coordinates(event) -> None:
		if event.inaxes is not axis:
			hover_label.set_visible(False)
			return
		if event.button is not None:
			if hover_label.get_visible():
				hover_label.set_visible(False)
				axis.figure.canvas.draw_idle()
			return

		for marker, connections, position in connection_markers:
			if not marker.get_visible():
				continue
			contains, _ = marker.contains(event)
			if not contains:
				continue
			connection_text = "\n".join(
				f"Node {connection['retained_node']} -> "
				f"{connection['constrained_node']}: "
				f"{', '.join(connection.get('dofs', [])) or 'no DOFs'}"
				for connection in connections
			)
			hover_label.set_text(f"Equal-DOF connection\n{connection_text}")
			hover_label.set_position((position[0], position[1]))
			hover_label.set_3d_properties(position[2], zdir="x")
			hover_label.set_visible(True)
			axis.figure.canvas.draw_idle()
			return

		for vector, node_id, load_type, components, values, magnitude, units in load_vectors:
			if not vector.get_visible():
				continue
			contains, _ = vector.contains(event)
			if not contains:
				continue

			x_coordinate, y_coordinate, z_coordinate = coordinates[node_id]
			component_text = ", ".join(
				f"{name}={value:.6g}"
				for name, value in zip(components, values)
			)
			hover_label.set_text(
				f"Node {node_id} {load_type.lower()} load\n"
				f"Magnitude: {magnitude:.6g} {units}\n{component_text}"
			)
			hover_label.set_position((x_coordinate, y_coordinate))
			hover_label.set_3d_properties(z_coordinate, zdir="x")
			hover_label.set_visible(True)
			axis.figure.canvas.draw_idle()
			return

		for vector, element_id, pressure, position in shell_load_vectors:
			if not vector.get_visible():
				continue
			contains, _ = vector.contains(event)
			if not contains:
				continue

			hover_label.set_text(
				f"Shell element {element_id} pressure load\n"
				f"Pressure: {pressure:.6g} N/m^2"
			)
			hover_label.set_position((position[0], position[1]))
			hover_label.set_3d_properties(position[2], zdir="x")
			hover_label.set_visible(True)
			axis.figure.canvas.draw_idle()
			return

		for support_marker, node_id in support_markers:
			contains, _ = support_marker.contains(event)
			if not contains:
				continue

			x_coordinate, y_coordinate, z_coordinate = coordinates[node_id]
			node_motion = node_motion_text(node_id)
			reaction = nodes[str(node_id)].get("reaction", [])
			reaction_text = ""
			if len(reaction) >= 6:
				reaction_text = (
					f"\nReaction force (N): Fx={reaction[0]:.6g}, "
					f"Fy={reaction[1]:.6g}, Fz={reaction[2]:.6g}"
					f"\nReaction moment (N m): Mx={reaction[3]:.6g}, "
					f"My={reaction[4]:.6g}, Mz={reaction[5]:.6g}"
				)
			hover_label.set_text(
				f"Node {node_id} support\n"
				f"x={x_coordinate:.6g}, y={y_coordinate:.6g}, z={z_coordinate:.6g}"
				f"{node_motion}"
				f"{reaction_text}"
			)
			hover_label.set_position((x_coordinate, y_coordinate))
			hover_label.set_3d_properties(z_coordinate, zdir="x")
			hover_label.set_visible(True)
			axis.figure.canvas.draw_idle()
			return

		contains, details = node_scatter.contains(event)
		if node_scatter.get_visible() and contains:
			node_index = details["ind"][0]
			node_id = node_ids[node_index]
			x_coordinate, y_coordinate, z_coordinate = node_coordinates[node_index]
			coincident_ids = sorted(
				coincident_node_ids[tuple(node_coordinates[node_index])]
			)
			node_label = (
				f"Nodes {', '.join(map(str, coincident_ids))}"
				if len(coincident_ids) > 1
				else f"Node {node_id}"
			)
			hover_label.set_text(
				f"{node_label}\n"
				f"x={x_coordinate:.6g}, y={y_coordinate:.6g}, z={z_coordinate:.6g}"
				f"{node_motion_text(node_id)}"
			)
			hover_label.set_position((x_coordinate, y_coordinate))
			hover_label.set_3d_properties(z_coordinate, zdir="x")
			hover_label.set_visible(True)
			axis.figure.canvas.draw_idle()
			return

		for collection, element_details in (
			(shell_surface_collection, shell_hover_details),
			(frame_line_collection, frame_hover_details),
		):
			if not collection.get_visible():
				continue
			contains, details = collection.contains(event)
			indices = details.get("ind", [])
			if contains and len(indices):
				element_id, midpoint, force_text = element_details[indices[0]]
				hover_label.set_text(f"Element {element_id}{force_text}")
				hover_label.set_position((midpoint[0], midpoint[1]))
				hover_label.set_3d_properties(midpoint[2], zdir="x")
				hover_label.set_visible(True)
				axis.figure.canvas.draw_idle()
				return

		hover_label.set_visible(False)
		axis.figure.canvas.draw_idle()

	axis.figure.canvas.mpl_connect("motion_notify_event", show_node_coordinates)

	model_extent = max(
		max(point[index] for point in node_coordinates)
		- min(point[index] for point in node_coordinates)
		for index in range(3)
	)
	nodal_displacements = {
		node_id: nodes[str(node_id)].get("displacement", [])[:3]
		for node_id in node_ids
	}
	max_displacement = max(
		(
			math.sqrt(sum(component ** 2 for component in displacement))
			for displacement in nodal_displacements.values()
		),
		default=0,
	)
	deformation_scale = model_extent * 0.1 / max_displacement if max_displacement else 0
	deformed_coordinates = {
		node_id: [
			coordinate[index]
			+ deformation_scale
			* (
				nodal_displacements[node_id][index]
				if len(nodal_displacements[node_id]) > index
				else 0
			)
			for index in range(3)
		]
		for node_id, coordinate in coordinates.items()
	}
	deformation_scale_label = f"{deformation_scale:.3g}x"
	elements = load_case["elements"]
	shell_faces = []
	deformed_shell_faces = []
	shell_hover_details = []
	frame_line_segments = []
	deformed_frame_line_segments = []
	frame_line_colors = []
	frame_hover_details = []
	for element_id, element in elements.items():
		element_node_ids = [int(node_id) for node_id in element["nodes"]]
		element_coordinates = [coordinates[node_id] for node_id in element_node_ids]
		is_shell = len(element_node_ids) >= 3
		closed_coordinates = (
			element_coordinates
			if len(element_coordinates) == 2
			else element_coordinates + [element_coordinates[0]]
		)
		if is_shell:
			shell_faces.append(element_coordinates)
		deformed_element_coordinates = [
			deformed_coordinates[node_id] for node_id in element_node_ids
		]
		deformed_closed_coordinates = (
			deformed_element_coordinates
			if len(deformed_element_coordinates) == 2
			else deformed_element_coordinates + [deformed_element_coordinates[0]]
		)
		if is_shell:
			deformed_shell_faces.append(deformed_element_coordinates)

		midpoint = [
			sum(point[index] for point in element_coordinates)
			/ len(element_coordinates)
			for index in range(3)
		]
		representative_forces = (
			representative_element_forces(element.get("forces", []))
			if len(element_node_ids) == 2
			else None
		)
		force_text = ""
		if representative_forces is not None:
			force_text = "\nInternal forces: " + ", ".join(
				f"{name}={value:.6g}"
				for name, value in representative_forces.items()
			)
		elif element.get("section_resultants"):
			force_text = (
				"\nShell section resultants at integration points: "
				+ ", ".join(
					f"{value:.6g}"
					for value in element["section_resultants"][:8]
				)
			)
		hover_details = (element_id, midpoint, force_text)
		if is_shell:
			shell_hover_details.append(hover_details)
		else:
			frame_line_segments.append(closed_coordinates)
			deformed_frame_line_segments.append(deformed_closed_coordinates)
			frame_line_colors.append("tab:gray")
			frame_hover_details.append(hover_details)

	shell_surface_collection = Poly3DCollection(
		shell_faces,
		facecolors="lightskyblue",
		edgecolors="tab:blue",
		linewidths=0.45,
		alpha=0.55,
		picker=True,
	)
	axis.add_collection3d(shell_surface_collection)
	deformed_shell_surface_collection = Poly3DCollection(
		deformed_shell_faces,
		facecolors="tab:red",
		edgecolors="tab:red",
		linewidths=0.45,
		alpha=0.35,
		visible=False,
	)
	axis.add_collection3d(deformed_shell_surface_collection)
	frame_line_collection = Line3DCollection(
		frame_line_segments,
		colors=frame_line_colors,
		linewidths=2,
		picker=5,
	)
	axis.add_collection3d(frame_line_collection)
	deformed_frame_line_collection = Line3DCollection(
		deformed_frame_line_segments,
		colors="tab:red",
		linewidths=2,
		linestyles="--",
		picker=5,
		visible=False,
	)
	axis.add_collection3d(deformed_frame_line_collection)

	deformed_node_scatter = axis.scatter(
		[deformed_coordinates[node_id][0] for node_id in node_ids],
		[deformed_coordinates[node_id][1] for node_id in node_ids],
		[deformed_coordinates[node_id][2] for node_id in node_ids],
		color="tab:red",
		edgecolors="black",
		linewidths=0.5,
		s=30,
		depthshade=False,
		label=f"Deformed nodes ({deformation_scale_label})",
		visible=False,
	)
	deformed_shape_visible = False
	node_markers_visible = True

	axis.set_title(load_case_name)
	axis.grid(False)
	axis.set_axis_off()
	axis.set_proj_type("ortho")
	axis.set_box_aspect(
		tuple(
			max(
				max(point[index] for point in node_coordinates)
				- min(point[index] for point in node_coordinates),
				model_extent * 0.02,
				1e-6,
			)
			for index in range(3)
		)
	)

	vector_length = model_extent * 0.1
	for direction, color, label in (
		((1, 0, 0), "tab:red", "X"),
		((0, 1, 0), "tab:green", "Y"),
		((0, 0, 1), "tab:blue", "Z"),
	):
		axis.quiver(
			0, 0, 0,
			*direction,
			length=vector_length,
			arrow_length_ratio=0.2,
			color=color,
			linewidth=1.5,
		)
		axis.text(
			direction[0] * vector_length,
			direction[1] * vector_length,
			direction[2] * vector_length,
			label,
			color=color,
		)

	def set_deformed_visible(visible: bool) -> None:
		nonlocal deformed_shape_visible
		deformed_shape_visible = visible
		deformed_node_scatter.set_visible(visible and node_markers_visible)
		deformed_frame_line_collection.set_visible(visible)
		deformed_shell_surface_collection.set_visible(visible)

	def set_nodes_visible(visible: bool) -> None:
		nonlocal node_markers_visible
		node_markers_visible = visible
		node_scatter.set_visible(visible)
		deformed_node_scatter.set_visible(visible and deformed_shape_visible)

	def set_loads_visible(visible: bool) -> None:
		for vector, *_ in load_vectors:
			vector.set_visible(visible)
		for vector, *_ in shell_load_vectors:
			vector.set_visible(visible)
		if not visible:
			hover_label.set_visible(False)

	def set_connections_visible(visible: bool) -> None:
		for marker, _, _ in connection_markers:
			marker.set_visible(visible)
		if not visible:
			hover_label.set_visible(False)

	return (
		set_deformed_visible,
		set_loads_visible,
		set_nodes_visible,
		set_connections_visible,
	)


def visualize_results(path: Path, input_path: Path | None = None) -> None:
	path = path.resolve()
	if input_path is None and "_output" in path.stem:
		candidate = path.with_name(path.stem.replace("_output", "_input") + path.suffix)
		if candidate.exists():
			input_path = candidate
	if input_path is not None:
		input_path = input_path.resolve()
	support_conditions = load_support_conditions(input_path)

	results = load_results(path)
	load_cases = list(results.items())
	figure = plt.figure(figsize=(7 * len(load_cases), 6))
	set_deformed_visibility = []
	set_loads_visibility = []
	set_nodes_visibility = []
	set_connections_visibility = []
	connection_constraints = load_connection_constraints(input_path)

	for index, (load_case_name, load_case) in enumerate(load_cases, start=1):
		axis = figure.add_subplot(1, len(load_cases), index, projection="3d")
		(
			set_deformed_visible,
			set_loads_visible,
			set_nodes_visible,
			set_connections_visible,
		) = plot_load_case(
			axis,
			load_case_name,
			load_case,
			support_conditions,
			load_nodal_loads(input_path, load_case_name),
			connection_constraints,
			load_shell_loads(input_path, load_case_name),
		)
		set_deformed_visibility.append(set_deformed_visible)
		set_loads_visibility.append(set_loads_visible)
		set_nodes_visibility.append(set_nodes_visible)
		set_connections_visibility.append(set_connections_visible)

	figure.suptitle(f"OpenSees results: {path.name}")
	figure.tight_layout(rect=(0, 0.08, 1, 0.95))
	button_axis = figure.add_axes([0.055, 0.015, 0.19, 0.05])
	deformation_button = Button(button_axis, "Show deformation", color="lightgray", hovercolor="gray")
	deformation_visible = False
	load_button_axis = figure.add_axes([0.285, 0.015, 0.19, 0.05])
	load_button = Button(load_button_axis, "Hide loads", color="lightgray", hovercolor="gray")
	loads_visible = True
	node_button_axis = figure.add_axes([0.515, 0.015, 0.19, 0.05])
	node_button = Button(node_button_axis, "Hide nodes", color="lightgray", hovercolor="gray")
	nodes_visible = True
	connection_button_axis = figure.add_axes([0.745, 0.015, 0.19, 0.05])
	connection_button = Button(
		connection_button_axis,
		"Hide constraints" if connection_constraints else "No constraints",
		color="lightgray",
		hovercolor="gray",
	)
	constraints_visible = bool(connection_constraints)
	connection_button.set_active(bool(connection_constraints))
	if not constraints_visible:
		connection_button.color = "0.9"
		connection_button.hovercolor = "0.9"

	def toggle_deformed_shape(_event) -> None:
		nonlocal deformation_visible
		deformation_visible = not deformation_visible
		for set_visible in set_deformed_visibility:
			set_visible(deformation_visible)
		deformation_button.label.set_text(
			"Hide deformation" if deformation_visible else "Show deformation"
		)
		figure.canvas.draw_idle()

	deformation_button.on_clicked(toggle_deformed_shape)

	def toggle_loads(_event) -> None:
		nonlocal loads_visible
		loads_visible = not loads_visible
		for set_visible in set_loads_visibility:
			set_visible(loads_visible)
		load_button.label.set_text("Hide loads" if loads_visible else "Show loads")
		figure.canvas.draw_idle()

	load_button.on_clicked(toggle_loads)

	def toggle_nodes(_event) -> None:
		nonlocal nodes_visible
		nodes_visible = not nodes_visible
		for set_visible in set_nodes_visibility:
			set_visible(nodes_visible)
		node_button.label.set_text("Hide nodes" if nodes_visible else "Show nodes")
		figure.canvas.draw_idle()

	node_button.on_clicked(toggle_nodes)

	def toggle_connections(event) -> None:
		nonlocal constraints_visible
		constraints_visible = not constraints_visible
		for set_visible in set_connections_visibility:
			set_visible(constraints_visible)
		connection_button.label.set_text(
			"Hide constraints" if constraints_visible else "Show constraints"
		)
		event.canvas.draw_idle()

	connection_button.on_clicked(toggle_connections)
	plt.show()


def main() -> None:
	parser = argparse.ArgumentParser(
		description="Plot OpenSees nodes and elements in 3D."
	)
	parser.add_argument(
		"results_file",
		nargs="?",
		type=Path,
		default=Path(__file__).with_name("tower_truss_example_opensees_output.json"),
		help="Path to the OpenSees output JSON file.",
	)
	parser.add_argument(
		"--input-file",
		type=Path,
		help="Path to the OpenSees input JSON file containing nodal supports.",
	)
	args = parser.parse_args()
	visualize_results(args.results_file, args.input_file)


if __name__ == "__main__":
	main()
