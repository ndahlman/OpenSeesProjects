import json
import math

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.axes3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Line3DCollection

from analysis_openseespy import run_opensees_locally
from tower_truss_example_opensees import create_tower_truss_input
from visualize_opensees_results import visualize_results


def test_tower_truss_analysis_and_visualization(tmp_path, monkeypatch):
    input_path = tmp_path / "tower_truss_input.json"
    output_path = tmp_path / "tower_truss_output.json"

    create_tower_truss_input(input_path)
    run_opensees_locally(str(input_path), str(output_path))

    model = json.loads(input_path.read_text(encoding="utf-8"))
    results = json.loads(output_path.read_text(encoding="utf-8"))
    expected_load_cases = {
        load_case["description"] for load_case in model["load_cases"]
    }
    expected_node_ids = {
        str(node["node_number"]) for node in model["nodes"]
    }
    expected_element_ids = {
        str(element["element_number"]) for element in model["frame_elements"]
    }

    assert set(results) == expected_load_cases
    for load_case in model["load_cases"]:
        case_results = results[load_case["description"]]
        assert set(case_results["nodes"]) == expected_node_ids
        assert set(case_results["elements"]) == expected_element_ids

        for node in case_results["nodes"].values():
            assert len(node["displacement"]) == 6
            assert len(node["reaction"]) == 6
            assert len(node["coordinates"]) == 3
            assert all(
                math.isfinite(value)
                for values in (
                    node["displacement"],
                    node["reaction"],
                    node["coordinates"],
                )
                for value in values
            )

        assert any(
            abs(component) > 0
            for node in case_results["nodes"].values()
            for component in node["displacement"][:3]
        )
        for element in case_results["elements"].values():
            assert len(element["nodes"]) == 2
            assert len(element["forces"]) == 12
            assert all(math.isfinite(force) for force in element["forces"])

    shown_figures = []
    monkeypatch.setattr(plt, "show", lambda: shown_figures.append(plt.gcf()))
    visualize_results(output_path, input_path)

    assert len(shown_figures) == 1
    figure = shown_figures[0]
    try:
        axes = [axis for axis in figure.axes if isinstance(axis, Axes3D)]
        assert len(axes) == len(expected_load_cases)
        for axis in axes:
            assert axis.get_title() in expected_load_cases
        figure.canvas.draw()
        for axis in axes:
            frame_collections = [
                collection
                for collection in axis.collections
                if isinstance(collection, Line3DCollection)
                and collection.get_visible()
            ]
            assert max(
                len(collection.get_segments()) for collection in frame_collections
            ) >= len(expected_element_ids)
    finally:
        plt.close(figure)
