import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt
from matplotlib.backend_bases import MouseEvent
from matplotlib.text import Annotation
from mpl_toolkits.mplot3d import proj3d

from visualize_opensees_results import plot_load_case


def test_hover_popup_is_a_screen_space_overlay():
	figure = plt.figure()
	try:
		axis = figure.add_subplot(111, projection="3d")
		plot_load_case(
			axis,
			"Hover test",
			{
				"nodes": {
					"1": {
						"coordinates": [0.0, 0.0, 0.0],
						"displacement": [0.0] * 6,
						"reaction": [0.0] * 6,
					},
					"2": {
						"coordinates": [2.0, 2.0, 2.0],
						"displacement": [0.01, 0.0, 0.0, 0.0, 0.0, 0.0],
						"reaction": [0.0] * 6,
					},
				},
				"elements": {
					"1": {
						"nodes": ["1", "2"],
						"forces": [0.0] * 12,
					}
				},
			},
			{},
		)
		figure.canvas.draw()

		x, y, _ = proj3d.proj_transform(0.0, 0.0, 0.0, axis.get_proj())
		pixel_x, pixel_y = axis.transData.transform((x, y))
		event = MouseEvent(
			"motion_notify_event", figure.canvas, pixel_x, pixel_y
		)
		figure.canvas.callbacks.process("motion_notify_event", event)

		hover_label = next(
			text for text in axis.texts if isinstance(text, Annotation)
		)
		assert hover_label.get_visible()
		assert hover_label.get_text().startswith("Node 1\n")
		assert hover_label.xy == (event.x, event.y)
		assert hover_label.get_zorder() > 100
		assert hover_label.get_clip_on() is False
	finally:
		plt.close(figure)
