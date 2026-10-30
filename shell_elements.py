"""Reinforced-concrete shell material and OpenSees shell-element helpers."""

import math
import re
from dataclasses import dataclass
from typing import Any

import openseespy.opensees as ops


_CONCRETE_GRADE_PATTERN = re.compile(r"^C(\d+(?:\.\d+)?)/\d+(?:\.\d+)?$")


@dataclass(frozen=True)
class ReinforcedConcreteShellMaterial:
	"""Elastic isotropic homogenization without cracking or nonlinear RC response."""

	concrete_grade: str
	poisson_ratio: float
	density: float
	concrete_E_modulus: float
	steel_E_modulus: float
	reinforcement_ratio_x: float
	reinforcement_ratio_y: float

	@classmethod
	def from_input(cls, material: dict[str, Any]) -> "ReinforcedConcreteShellMaterial":
		grade = material.get("concrete_grade")
		match = (
			_CONCRETE_GRADE_PATTERN.fullmatch(grade)
			if isinstance(grade, str)
			else None
		)
		if match is None:
			raise ValueError(
				"Shell concrete_grade must use the format 'C30/37'."
			)

		fck = float(match.group(1))
		concrete_E_modulus = material.get(
			"E_modulus", 22e9 * ((fck + 8.0) / 10.0) ** 0.3
		)
		reinforcement = material.get("reinforcement", {})
		if not isinstance(reinforcement, dict):
			raise ValueError("Shell reinforcement must be an object.")

		properties = cls(
			concrete_grade=grade,
			poisson_ratio=material.get("poisson_ratio", 0.2),
			density=material.get("density", 2500.0),
			concrete_E_modulus=concrete_E_modulus,
			steel_E_modulus=reinforcement.get("steel_E_modulus", 200e9),
			reinforcement_ratio_x=reinforcement.get("ratio_x", 0.0),
			reinforcement_ratio_y=reinforcement.get("ratio_y", 0.0),
		)
		properties.validate()
		return properties

	def validate(self) -> None:
		values = (
			self.poisson_ratio,
			self.density,
			self.concrete_E_modulus,
			self.steel_E_modulus,
			self.reinforcement_ratio_x,
			self.reinforcement_ratio_y,
		)
		if not all(math.isfinite(value) for value in values):
			raise ValueError("Shell material properties must be finite numbers.")
		if self.concrete_E_modulus <= 0 or self.steel_E_modulus <= 0:
			raise ValueError("Shell concrete and reinforcement moduli must be positive.")
		if self.density <= 0:
			raise ValueError("Shell material density must be positive.")
		if not -1.0 < self.poisson_ratio < 0.5:
			raise ValueError("Shell Poisson ratio must be between -1 and 0.5.")
		if any(
			ratio < 0 or ratio >= 1
			for ratio in (self.reinforcement_ratio_x, self.reinforcement_ratio_y)
		):
			raise ValueError("Shell reinforcement ratios must be in [0, 1).")

	@property
	def effective_E_modulus(self) -> float:
		average_reinforcement_ratio = (
			self.reinforcement_ratio_x + self.reinforcement_ratio_y
		) / 2.0
		return (
			(1.0 - average_reinforcement_ratio) * self.concrete_E_modulus
			+ average_reinforcement_ratio * self.steel_E_modulus
		)


def create_opensees_shell_elements(input_data: dict[str, Any]) -> None:
	"""Create four-node MITC4 shells with homogenized RC elastic plate sections."""
	materials = {
		str(tag): ReinforcedConcreteShellMaterial.from_input(properties)
		for tag, properties in input_data.get("shell_materials", {}).items()
	}
	node_numbers = {
		node["node_number"] for node in input_data.get("nodes", [])
	}
	for element in input_data.get("shell_elements", []):
		node_tags = element.get("node_numbers")
		if (
			element.get("element_type", "ShellMITC4") != "ShellMITC4"
			or not isinstance(node_tags, list)
			or len(node_tags) != 4
			or len(set(node_tags)) != 4
			or any(
				type(node_tag) is not int or node_tag not in node_numbers
				for node_tag in node_tags
			)
		):
			raise ValueError(
				f"Shell element {element.get('element_number')} must be a "
				"ShellMITC4 with four distinct, existing node numbers."
			)

		material_tag = str(element["material_number"])
		if material_tag not in materials:
			raise ValueError(
				f"Shell element {element['element_number']} references unknown "
				f"shell material {material_tag}."
			)
		material = materials[material_tag]
		thickness = element.get(
			"thickness",
			input_data["shell_materials"][material_tag].get("thickness"),
		)
		if (
			not isinstance(thickness, (int, float))
			or not math.isfinite(thickness)
			or thickness <= 0
		):
			raise ValueError(
				f"Shell element {element['element_number']} requires a positive thickness."
			)

		element_tag = element["element_number"]
		ops.section(
			"ElasticMembranePlateSection",
			element_tag,
			material.effective_E_modulus,
			material.poisson_ratio,
			thickness,
			material.density,
		)
		ops.element("ShellMITC4", element_tag, *node_tags, element_tag)


def create_opensees_shell_loads(shell_loads: list[dict[str, Any]]) -> None:
	"""Apply normal pressure loads to shell elements."""
	for load in shell_loads:
		pressure = load.get("pressure")
		if not isinstance(pressure, (int, float)) or not math.isfinite(pressure):
			raise ValueError("Shell pressure loads must be finite numbers.")
		ops.eleLoad(
			"-ele",
			load["element_number"],
			"-type",
			"-shell",
			pressure,
		)


def create_opensees_frame_loads(frame_loads: list[dict[str, Any]]) -> None:
	"""Apply uniform local-axis loads to 3D frame elements."""
	for load in frame_loads:
		components = tuple(
			load.get(component, 0.0) for component in ("Wy", "Wz", "Wx")
		)
		if not all(
			isinstance(component, (int, float)) and math.isfinite(component)
			for component in components
		):
			raise ValueError("Frame uniform-load components must be finite numbers.")
		ops.eleLoad(
			"-ele",
			load["element_number"],
			"-type",
			"-beamUniform",
			*components,
		)
