import re
import pprint
import itertools

import numpy as np
import matplotlib.pyplot as plt
from shapely.geometry import LineString, Point, Polygon


def load_boxes(file_name="trigger_boxes.log"):
	"""Load all bounding boxes from a log file."""

	with open(file_name, "r") as file_:
		all_lines = file_.readlines()

	# remove date and LogFMRI
	all_lines = [line.split("LogFMRI: ")[1] for line in all_lines]

	# split by Trigger box
	box = None
	all_boxes = []
	for line in all_lines:

		if line[-1:] == '\n':
			line = line[:-1]

		if "Trigger box " in line:  # save and reset the current box
			if box is not None:
				if False:
					pprint.pprint(box)
				all_boxes.append(box)
			box = dict()

		if "Trigger box " in line:	# name
			box["Trigger box"] = line.split("Trigger box ")[1]
		elif "Rotation" in line:	# location and rotation
			x, y, z, pitch, yaw, roll = [float(value) for value in re.findall('[0-9-.]+', line)]
			box["Rotation"] = (pitch, yaw, roll)
			box['Origin'] = (x, y, z)

		elif "Hashing" in line:
			box["Hashing"] = line.split("Hashing ")[1]
		elif "ID" in line:
			box["ID"] = line.split("ID ")[1]
		elif "Extent" in line:		# box size
			x, y, z = [float(value) for value in re.findall('[0-9-.]+', line)]
			box["BoxExtent"] = (x, y, z)

		else:
			raise ValueError(f"Unrecognized line: '{line}'.")

	# add last box
	all_boxes.append(box)

	return all_boxes


def get_bounding_box(box):
	box = add_AB(box)
	yaw = box["Rotation"][1]
	angle = yaw / 180. * np.pi
	width = box["BoxExtent"][1]
	height = box["BoxExtent"][0]

	points = np.array([[-height, -width],
					   [-height,  width],
					   [ height,  width],
					   [ height, -width]])

	rotation = np.array([[np.cos(angle), -np.sin(angle)],
						 [np.sin(angle),  np.cos(angle)]])

	points = points.dot(rotation.transpose())
	points += [box["Origin"][0], box["Origin"][1]]

	A = Point(points[0, :])
	B = Point(points[1, :])
	C = Point(points[2, :])
	D = Point(points[3, :])
	return [[A, B], [B, C], [C, D], [D, A]]


def GetBoundingPoints(box, ShapelyPoint = True):
	"""
	Gets the 4 corners of the road box in order
	@param box: 			dict, dictionary representation of box parsed from carla Log
	@param ShapelyPoint:	bool, return list of shapely.Points?
	@return: list<shapely.Point>
	"""
	box = add_AB(box)
	yaw = box["Rotation"][1]
	angle = yaw / 180. * np.pi
	width = box["BoxExtent"][1]
	height = box["BoxExtent"][0]

	points = np.array([[-height, -width],
					   [-height,  width],
					   [ height,  width],
					   [ height, -width]])

	rotation = np.array([[np.cos(angle), -np.sin(angle)],
						 [np.sin(angle),  np.cos(angle)]])

	points = points.dot(rotation.transpose())
	points += [box["Origin"][0], box["Origin"][1]]

	if ShapelyPoint:
		return [Point(points[i, :]) for i in range(4)]
	else:
		return [points[i, :] for i in range(4)]


def plot_box(box):
	if is_a_road(box) or is_a_dirt_road(box):
		color = 'C0' if is_a_road(box) else 'C4'
		for A, B in get_bounding_box(box):
			plt.plot([A.x, B.x], [A.y, B.y], color=color)
	else:
		X, Y, _ = box["Origin"]
		dX, dY, _ = box["BoxExtent"]
		xx = [X - dX, X + dX]
		y0 = [Y - dY, Y - dY]
		y1 = [Y + dY, Y + dY]
		plt.fill_between(xx, y0, y1, color='C1', alpha=0.8)


def plot_boxes(all_boxes, debug=True, show=True):
	"""Plot the bounding boxes on a 2D figure."""

	plt.figure(figsize=(10, 10))

	# plot all bounding boxes
	for box in all_boxes:
		plot_box(box)

	# plot all intersections
	road_boxes = [
		box for box in all_boxes if is_a_road(box) or is_a_dirt_road(box)
	]
	road_edges = [add_AB(box) for box in road_boxes]
	for edge_0, edge_1 in itertools.combinations(road_edges, 2):
		intersection = intersection_point(edge_0, edge_1)
		if intersection is not None:
			plt.scatter([intersection.x], [intersection.y], c="r")

	plt.gca().invert_yaxis()
	plt.axis('equal')
	if show:
		plt.show()


def is_a_road(box):
	"""Return whether the bounding box is a road."""
	dX, dY, dZ = box["BoxExtent"]
	return (499 < dX < 501) or (499 < dY < 501)


def is_a_dirt_road(box):
	"""Return whether the bounding box is a dirt road."""
	return "CR" in box["Trigger box"]


def intersection_point(edge_0, edge_1, debug=False):
	"""
	Compute the intersection of two straight roads.

	@return: Shapely.Point?
	"""
	line_0 = LineString([edge_0["A"], edge_0["B"]])
	line_1 = LineString([edge_1["A"], edge_1["B"]])
	point = line_0.intersection(line_1)

	if isinstance(point, Point):
		return point
	else:
		# if the edges do not intersect, check the bounding boxes
		box1 = Polygon(GetBoundingPoints(edge_0, False))
		box2 = Polygon(GetBoundingPoints(edge_1, False))

		# compute intersection approximation if the bounding boxes overlap
		if (box1.intersects(box2)):
			if debug:
				plt.figure()
				plot_box(edge_0)
				plot_box(edge_1)

			intersection = box1.intersection(box2)
			result = intersection.centroid

			if debug:
				if result is not None:
					plt.scatter([result.x], [result.y], c='r')
				plt.axis("equal")
				plt.show()
		else:
			result = None

		return result


def add_AB(box):
	"""
	Add (A, B) to the dict, starting and ending points of the road.

	@param box:	dict, results form parsing logs
	"""

	X, Y, Z = box["Origin"]
	dX, dY, dZ = box["BoxExtent"]
	yaw = box["Rotation"][1]

	if is_a_dirt_road(box) or is_a_road(box):
		alpha = yaw / 180. * np.pi
		length = dX #/ 2		# box extent are reported as edge length

		# if length > 1e5:
		# 	raise
		box["A"] = Point(X - length * np.cos(alpha),
						 Y - length * np.sin(alpha))
		box["B"] = Point(X + length * np.cos(alpha),
						 Y + length * np.sin(alpha))
	else:
		raise RuntimeError()

	return box


def compute_nodes_and_paths(all_boxes):
	"""Create nodes and paths lists."""
	road_boxes = [
		box for box in all_boxes if is_a_road(box) or is_a_dirt_road(box)
	]
	road_edges = [add_AB(box) for box in road_boxes]

	# register start and end nodes
	all_nodes = []
	for edge in road_edges:
		all_nodes.append(edge["A"])
		all_nodes.append(edge["B"])
		idx = len(all_nodes) - 1
		edge["path"] = [idx - 1, idx]

	# find intersections
	for edge_0, edge_1 in itertools.combinations(road_edges, 2):
		intersection = intersection_point(edge_0, edge_1)
		if intersection is not None:
			all_nodes.append(intersection)
			idx = len(all_nodes) - 1
			edge_0["path"].append(idx)
			edge_1["path"].append(idx)

	# merge nodes that are very close (fix misalignments and ends of road)
	for ii, jj in itertools.combinations(np.arange(len(all_nodes)), 2):
		distance = all_nodes[ii].distance(all_nodes[jj])
		if distance < 500.0:
			for edge in road_edges:
				while ii in edge["path"]:
					edge["path"][edge["path"].index(ii)] = jj

	# remove duplicate nodes in paths
	for edge in road_edges:
		edge["path"] = list(np.unique(edge["path"]))

	# sort nodes in each path
	for edge in road_edges:
		# find the point the furthest from the others
		nodes = [all_nodes[idx] for idx in edge["path"]]
		distance_sum = [
			sum(node_0.distance(node_1) for node_0 in nodes)
			for node_1 in nodes
		]
		idx = np.argmax(distance_sum)

		# select the order, taking the closest point iteratively
		order = [idx]
		while len(order) < len(edge["path"]):
			distances = [
				node_0.distance(nodes[order[-1]])
				for ii, node_0 in enumerate(nodes) if ii not in order
			]
			indices = [
				ii for ii, node_0 in enumerate(nodes) if ii not in order
			]
			idx = np.argmin(distances)
			order.append(indices[idx])
		np.testing.assert_array_equal(np.sort(order), np.arange(len(order)))
		edge["path"] = list(np.array(edge["path"])[order])

	# remove start and end nodes of each road, if not used in other roads
	for ii in range(len(road_edges)):
		edge = road_edges[ii]
		used_in_others = list(
			itertools.chain(*[
				road_edges[jj]["path"]
				for jj in range(len(road_edges)) if ii != jj
			]))

		if len(edge["path"]) >= 3:
			if edge["path"][-1] not in used_in_others:
				edge["path"] = edge["path"][:-1]

		if len(edge["path"]) >= 3:
			if edge["path"][0] not in used_in_others:
				edge["path"] = edge["path"][1:]

	# remove unused nodes
	ii = 0
	while ii < len(all_nodes):
		used = list(itertools.chain(*[edge["path"] for edge in road_edges]))
		if ii not in used:
			all_nodes.pop(ii)
			for edge in road_edges:
				edge["path"] = [
					idx if idx < ii else idx - 1 for idx in edge["path"]
				]
		else:
			ii += 1

	return all_nodes, road_edges


def write_osm_xml(all_nodes, road_edges, filename):
	"""write the graph as an open street map (OSM) xml file."""

	# get maximum coordinates
	min_x = min([node.x for node in all_nodes])
	max_x = max([node.x for node in all_nodes])
	min_y = min([node.y for node in all_nodes])
	max_y = max([node.y for node in all_nodes])

	# create xml in a open street map style
	lines = []
	lines.append('<?xml version="1.0" encoding="utf-8"?>')
	lines.append('<osm units="cm">')
	lines.append(f'    <bounds minlat="{min_y:.2f}" maxlat="{max_y:.2f}" '
				 f'minlon="{min_x:.2f}" maxlon="{max_x:.2f}" />')

	# add nodes
	for ii, node in enumerate(all_nodes):
		lines.append(f'    <node id="{ii}" lon="{node.x:.2f}" '
					 f'lat="{node.y:.2f}" />')

	# add roads (edges)
	for ii, edge in enumerate(road_edges):
		lines.append(f'    <way id="{ii}">')
		for idx in edge["path"]:
			lines.append(f'        <nd ref="{idx}" />')
		lines.append('        <tag k="highway" v="primary" />')
		lines.append(f'        <tag k="name" v="{edge["Trigger box"]}" />')
		lines.append(f'    </way>')

	lines.append('</osm>')

	# write to file
	xml = "\n".join(lines)
	with open(filename, "w") as ff:
		ff.write(xml)

	return xml


if __name__ == "__main__":
	all_boxes = load_boxes()

	# plot_boxes(all_boxes)

	filename = "town_medium_osm.xml"
	all_nodes, road_edges = compute_nodes_and_paths(all_boxes)
	write_osm_xml(all_nodes, road_edges, filename)


	# # import Text-Navigation parser
	# import runpy
	# textnav = runpy.run_path("../../../Text-Navigation/OSMParser.py")
	# OpenStreetMap = textnav['OpenStreetMap']
	#
	# # plot the graph
	# osm = OpenStreetMap(filename)
	# plot_boxes(all_boxes, show=False)
	# osm.Plot(ax=plt.gca())
