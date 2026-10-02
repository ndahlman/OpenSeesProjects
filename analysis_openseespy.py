import json

import math

from typing import List

import openseespy.opensees as ops
import time


def round_list(input_list, decimal_places):
    return [round(num, decimal_places) for num in input_list]


##############################################################################################################
### functions relating to opensees_locally_input.json
##############################################################################################################


def create_opensees_nodes_from_input_json(opensees_locally_input_dict):
    for node in opensees_locally_input_dict["nodes"]:
        ops.node(
            node["node_number"],
            node["x_coordinate"],
            node["y_coordinate"],
            node["z_coordinate"],
        )
        # print(node["node_number"], node["x_coordinate"], node["y_coordinate"], node["z_coordinate"])


def create_opensees_supports_from_input_json(opensees_locally_input_dict):
    for support in opensees_locally_input_dict["nodal_supports"]:
        ops.fix(
            support["node_number"],
            support["ux"],
            support["uy"],
            support["uz"],
            support["rx"],
            support["ry"],
            support["rz"],
        )
        # print(support["node_number"], support['ux'], support['uy'], support['uz'], support['rx'], support['ry'], support['rz'])


def create_opensees_frame_elemnts_from_input_json(opensees_locally_input_dict):
    create_geomTransf(opensees_locally_input_dict)

    for element in opensees_locally_input_dict["frame_elements"]:
        cross_section = opensees_locally_input_dict["cross_sections"][
            str(element["cross_section_number"])
        ]
        material = opensees_locally_input_dict["materials"][
            str(cross_section["material_number"])
        ]
        mass = cross_section["area"] * material["density"]
        geom_transf_tag = element["element_number"]
        ops.element(
            element["element_type"],
            element["element_number"],
            element["start_node_number"],
            element["end_node_number"],
            cross_section["area"],
            material["E_modulus"],
            material["G_modulus"],
            cross_section["Jxx"],
            cross_section["Iz"],
            cross_section["Iy"],
            geom_transf_tag,
            "-mass",
            mass,
            "-lMass",
        )
        # print(element["element_number"], element["start_node_number"], element["end_node_number"], cross_section["area"], cross_section["E_modulus"], cross_section["G_modulus"], cross_section["Jxx"], cross_section["Iz"], cross_section["Iy"], geom_transf_tag, '-mass', mass, "-lMass")


def create_geomTransf(opensees_locally_input_dict) -> None:
    """Creates geometric transformations for frame elements. Matching element number"""
    for element in opensees_locally_input_dict["frame_elements"]:
        end_node_number = element["end_node_number"]
        start_node_number = element["start_node_number"]
        end_node = next(
            node
            for node in opensees_locally_input_dict["nodes"]
            if node["node_number"] == end_node_number
        )
        start_node = next(
            node
            for node in opensees_locally_input_dict["nodes"]
            if node["node_number"] == start_node_number
        )

        vector_X_local = [
            end_node["x_coordinate"] - start_node["x_coordinate"],
            end_node["y_coordinate"] - start_node["y_coordinate"],
            end_node["z_coordinate"] - start_node["z_coordinate"],
        ]

        vector_X_local_unit = normalize_vector(vector_X_local)

        if vector_X_local_unit == [0.0, 1.0, 0.0] or vector_X_local_unit == [
            0.0,
            -1.0,
            0.0,
        ]:
            arbitrary_vector_Y = [1.0, 0.0, 0.0]
        else:
            arbitrary_vector_Y = [0.0, 1.0, 0.0]

        vector_Z_local = cross_product(vector_X_local_unit, arbitrary_vector_Y)
        vector_Z_local_unit = normalize_vector(vector_Z_local)

        element_number = element["element_number"]

        transformation_type = "Linear"
        # Other options
        # transformation_type = "PDelta"
        # transformation_type = "Corotational"
        ops.geomTransf(
            transformation_type,
            element_number,
            vector_Z_local_unit[0],
            vector_Z_local_unit[1],
            vector_Z_local_unit[2],
        )


def normalize_vector(vector: List[float]) -> List[float]:
    vector_length = math.sqrt(vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2)

    # Avoid division by zero if the vector has zero length
    if vector_length == 0:
        return [0.0, 0.0, 0.0]

    unit_vector = [
        vector[0] / vector_length,
        vector[1] / vector_length,
        vector[2] / vector_length,
    ]

    return unit_vector


def cross_product(vector1: List[float], vector2: List[float]) -> List[float]:
    x = vector1[1] * vector2[2] - vector1[2] * vector2[1]
    y = vector1[2] * vector2[0] - vector1[0] * vector2[2]
    z = vector1[0] * vector2[1] - vector1[1] * vector2[0]
    return [x, y, z]


def create_self_weight_elements(opensees_locally_input_dict):
    gravity_constant = -9.81  # m/s^2
    for element in opensees_locally_input_dict["frame_elements"]:
        start_node_number = element["start_node_number"]
        end_node_number = element["end_node_number"]

        cross_section = opensees_locally_input_dict["cross_sections"][
            str(element["cross_section_number"])
        ]
        material = opensees_locally_input_dict["materials"][
            str(cross_section["material_number"])
        ]

        area = cross_section["area"]
        density = material["density"]
        mass_per_meter = area * density

        start_node = next(
            node
            for node in opensees_locally_input_dict["nodes"]
            if node["node_number"] == start_node_number
        )
        end_node = next(
            node
            for node in opensees_locally_input_dict["nodes"]
            if node["node_number"] == end_node_number
        )

        length_element = math.sqrt(
            (end_node["x_coordinate"] - start_node["x_coordinate"]) ** 2
            + (end_node["y_coordinate"] - start_node["y_coordinate"]) ** 2
            + (end_node["z_coordinate"] - start_node["z_coordinate"]) ** 2
        )

        total_self_weight_element = gravity_constant * mass_per_meter * length_element

        ops.load(
            start_node_number, 0.0, 0.0, total_self_weight_element / 2, 0.0, 0.0, 0.0
        )
        ops.load(
            end_node_number, 0.0, 0.0, total_self_weight_element / 2, 0.0, 0.0, 0.0
        )


def create_opensees_nodal_loads_from_input_json(nodal_loads_dict):
    for load in nodal_loads_dict:
        ops.load(
            load["node_number"],
            load["Fx"],
            load["Fy"],
            load["Fz"],
            load["Mx"],
            load["My"],
            load["Mz"],
        )


# ===============================================================================
# OpenSees Analysis
# ===============================================================================
def run_opensees_locally(input_json_path: str, output_json_path: str):
    start_time = time.time()

    with open(input_json_path, "r") as json_file:
        opensees_locally_input_dict = json.load(json_file)

    output_dict = {}

    for load_case in opensees_locally_input_dict["load_cases"]:
        # remove existing model
        ops.wipe()

        # Create geometry and boundary conditions --------------------------------------

        ops.model("basic", "-ndm", 3, "-ndf", 6)

        create_opensees_nodes_from_input_json(opensees_locally_input_dict)

        create_opensees_supports_from_input_json(opensees_locally_input_dict)

        create_opensees_frame_elemnts_from_input_json(
            opensees_locally_input_dict
        )

        # Create loads ---------------------------------------------------------------

        # create TimeSeries
        ops.timeSeries("Linear", 1)

        # create a plain load pattern
        ops.pattern("Plain", 1, 1)
        if load_case["include_self_weight"]:
            create_self_weight_elements(opensees_locally_input_dict)

        create_opensees_nodal_loads_from_input_json(load_case["nodal_loads"])

        # Run analysis ---------------------------------------------------------------

        # create SOE
        ops.system("BandSPD")

        # create DOF number
        ops.numberer("RCM")

        # create constraint handler
        ops.constraints("Transformation")

        NSteps = 5
        # create integrator
        ops.integrator("LoadControl", 1.0 / NSteps)

        # create algorithm
        ops.algorithm("Newton")

        # create analysis object
        ops.analysis("Static")

        # perform the analysis
        ops.initialize()
        ok = ops.analyze(NSteps)

        # Print results ---------------------------------------------------------------
        if ok != 0:
            print("Analysis failed")

        node_tags = ops.getNodeTags()
        node_results = {}
        ops.reactions()  # command needed to get the reactions
        for node in node_tags:
            node_displacements = ops.nodeDisp(node)
            node_reaction = ops.nodeReaction(node)
            node_coordinates = ops.nodeCoord(node)
            node_results[node] = {
                "displacement": node_displacements,
                "reaction": round_list(node_reaction, 2),
                "coordinates": node_coordinates,
            }

        element_tags = ops.getEleTags()
        element_results = {}
        for element in element_tags:
            element_forces = ops.eleResponse(element, 'localForce')
            element_nodes = ops.eleNodes(element)
            element_results[element] = {
                "forces": round_list(element_forces, 2),
                "nodes": element_nodes,
            }

        results_dict = {
            "nodes": node_results,
            "elements": element_results,
        }

        output_dict[load_case["description"]] = results_dict

        # Clean the model
        ops.wipe()

    # Save the dictionary to a JSON file
    # create json output file
    json_file_path = output_json_path
    with open(json_file_path, "w") as json_file:
        json.dump(output_dict, json_file)
    # Print the time it took to run the analysis
    end_time = time.time()
    elapsed_time_seconds = end_time - start_time
    elapsed_time_minutes = round(elapsed_time_seconds / 60, 2)

    print(f"Elapsed time: {elapsed_time_seconds} seconds")
    print(f"Elapsed time: {elapsed_time_minutes} minutes")

# Running the function with the specified input and output JSON files
# run_opensees_locally("opensees_locally_input.json", "opensees_locally_output.json")



