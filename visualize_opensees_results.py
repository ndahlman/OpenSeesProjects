"""Visualize OpenSees nodes and frame elements from a results JSON file."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt


def load_results(path: Path) -> dict:
	with path.open("r", encoding="utf-8") as json_file:
		return json.load(json_file)


def plot_load_case(axis, load_case_name: str, load_case: dict) -> None:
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
		s=45,
		depthshade=True,
		picker=True,
		label="Nodes",
	)
	element_lines = []
	hover_label = axis.text(
		0, 0, 0, "", visible=False,
		bbox={"boxstyle": "round,pad=0.3", "fc": "white", "alpha": 0.9},
	)

	def show_node_coordinates(event) -> None:
		if event.inaxes is not axis:
			hover_label.set_visible(False)
			return

		contains, details = node_scatter.contains(event)
		if contains:
			node_index = details["ind"][0]
			node_id = node_ids[node_index]
			x_coordinate, y_coordinate, z_coordinate = node_coordinates[node_index]
			hover_label.set_text(
				f"Node {node_id}\n"
				f"x={x_coordinate:.6g}, y={y_coordinate:.6g}, z={z_coordinate:.6g}"
			)
			hover_label.set_position((x_coordinate, y_coordinate))
			hover_label.set_3d_properties(z_coordinate, zdir="x")
			hover_label.set_visible(True)
			axis.figure.canvas.draw_idle()
			return

		for element_id, line, midpoint in element_lines:
			contains, _ = line.contains(event)
			if contains:
				hover_label.set_text(f"Element {element_id}")
				hover_label.set_position((midpoint[0], midpoint[1]))
				hover_label.set_3d_properties(midpoint[2], zdir="x")
				hover_label.set_visible(True)
				axis.figure.canvas.draw_idle()
				return

		hover_label.set_visible(False)
		axis.figure.canvas.draw_idle()

	axis.figure.canvas.mpl_connect("motion_notify_event", show_node_coordinates)

	elements = load_case["elements"]
	for element_id, element in elements.items():
		start_node, end_node = element["nodes"]
		start = coordinates[int(start_node)]
		end = coordinates[int(end_node)]
		line = axis.plot(
			[start[0], end[0]],
			[start[1], end[1]],
			[start[2], end[2]],
			color="tab:gray",
			linewidth=2,
			picker=5,
		)[0]

		midpoint = [(start[index] + end[index]) / 2 for index in range(3)]
		element_lines.append((element_id, line, midpoint))
		#axis.text(
		#	midpoint[0], midpoint[1], midpoint[2], f"e{element_id}",
		#	color="tab:red", fontsize=8,
		#)

	axis.set_title(load_case_name)
	axis.set_xlabel("X")
	axis.set_ylabel("Y")
	axis.set_zlabel("Z")
	axis.set_box_aspect((1, 1, 1))
	axis.legend(loc="best")


def visualize_results(path: Path) -> None:
	path = path.resolve()
	results = load_results(path)
	load_cases = list(results.items())
	figure = plt.figure(figsize=(7 * len(load_cases), 6))

	for index, (load_case_name, load_case) in enumerate(load_cases, start=1):
		axis = figure.add_subplot(1, len(load_cases), index, projection="3d")
		plot_load_case(axis, load_case_name, load_case)

	figure.suptitle(f"OpenSees results: {path.name}")
	figure.tight_layout()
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
	args = parser.parse_args()
	visualize_results(args.results_file)


if __name__ == "__main__":
	main()
