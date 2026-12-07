from __future__ import print_function

from typing import List

import numpy
from matplotlib import path
from shapely.geometry import Polygon

TWO_PI = numpy.pi * 2


def rotationMatrix(A, B):
	"""
	Calculates the rotation matrix from vector A to vector B

	@param A:	3/2d vector
	@param B:	3/2d vector
	@return:	3/2x3/2 matrix
	"""
	vectSize = A.shape[0]

	A = A.astype(numpy.float64)  # cast to doubles first
	B = B.astype(numpy.float64)
	A /= numpy.linalg.norm(A)  # unit vectors
	B /= numpy.linalg.norm(B)

	if A.shape[0] == 2:
		A = numpy.append(A, 0)
		B = numpy.append(B, 0)

	rotation = numpy.eye(3)

	cos = A[0] * B[0] + A[1] * B[1] + A[2] * B[2]  # cosine between two vectors
	v = numpy.cross(A, B)  # cross product between A and B
	sscp = numpy.array([[0, -v[2], v[1]],  # skew-symmetric cross product
						[v[2], 0, -v[0]],
						[-v[1], v[0], 0]])

	rotation += sscp
	rotation += numpy.linalg.matrix_power(sscp, 2) / (1 + cos)

	if vectSize == 2:
		rotation = rotation[:2, :2]

	return rotation

def cart2spherical(cart):
	"""
	Converts 3d cartesian coordinates to spherical array
	@param cart: 	3-ple or nx3 array of cartesian coords  (assumes [x, y, z])
	@return: 		3-ple or nx3 array of spherical coords in [radius, azimuth, elevation]
	"""
	sphericals = numpy.zeros(cart.shape)
	planarRadius = cart[:, 0] ** 2 + cart[:, 1] ** 2						# planar radius of vectors on xy plane
	sphericals[:, 0] = numpy.sqrt(planarRadius + cart[:, 1] ** 2)			# radius
	sphericals[:, 1] = numpy.arctan2(numpy.sqrt(planarRadius), cart[:, 2])
	sphericals[:, 2] = numpy.arctan2(sphericals[:, 1], sphericals[:, 0])
	return sphericals


def cart2polar(cart, degrees = False):
	"""
	Converts cartesian coordinates to polar, or a nx2 array
	@param cart: 	2ple or nx2 array of cartesian coords (assumes [x, y, z]
	@param degrees:	return angles in degrees instead of radians?
	@return:		2ple or nx2 array [angle, length] of polar coords on 0 -> 2 pi scale
	"""

	# many coords
	# SEE THIS IS HOW OVERLOADING IS USEFUL BUT NOOOOO I HAVE TO WRITE THIS WEIRD RECURSIVE THING
	cart = numpy.array(cart)
	if (cart.size > 2):
		out = numpy.zeros(cart.shape)
		for i in range(cart.shape[0]):
			out[i, :] = cart2polar(cart[i, :], degrees)
		return out

	norm = numpy.linalg.norm(numpy.array(cart))
	angle = numpy.arctan2(cart[1], cart[0])
	# because atan2 is on a pi -> -pi scale
	angle = angle + 2 * numpy.pi if angle < 0 else angle
	if degrees:
		angle = numpy.rad2deg(angle)
	return numpy.array([angle, norm])


def polar2cart(polar, degrees = False):
	"""
	Polar to cartesian conversion, polar is [angle, distance]
	@param polar:	2ple or nx2 array of polar coords
	@param degrees:	is the angle in degrees instead of radians?
	@return:		2ple or nx2 array of cartesian coords
	"""
	polar = numpy.array(polar)	# in case it's a list

	# many coords
	# SEE THIS IS HOW OVERLOADING IS USEFUL BUT NOOOOO I HAVE TO WRITE THIS WEIRD RECURSIVE THING
	if (polar.size > 2):
		out = numpy.zeros(polar.shape)
		for i in range(polar.shape[0]):
			out[i, :] = polar2cart(polar[i, :], degrees)
		return out

	angle = numpy.deg2rad(polar[0]) if degrees else polar[0]

	return numpy.array([numpy.cos(angle) * polar[1], numpy.sin(angle) * polar[1]])


def isPointInPolygon(point, polygon):
	"""
	Determines whether the point is inside a polygon

	@param point:		tuple<float, float> of a point
	@param polygon: 	[n x 2] list or array of *consecutive* vertices of the polygon
	@return: 			bool, is the point inside?
	"""
	crossings = 0
	if type(polygon) == list:
		arr = numpy.zeros([len(polygon), 2])
		for i in range(len(polygon)):
			arr[i, :] = polygon[i]
		vertices = arr  # this type-switching kills me to the heart, but what can you do when the language is fucking weakly typed and you can't overload?
	else:
		vertices = polygon

	# if the first vertex isn't also the last one, append it for loop completions
	if not numpy.allclose(vertices[0, :], vertices[-1, :]):
		vertices = numpy.vstack((vertices, vertices[0, :]))

	shape = path.Path(vertices)
	return shape.contains_point(tuple(point))

	# raycaster
	#
	# for i in range(vertices.shape[0] - 1):		# loop through all edges
	# 	if ((vertices[i, 1] <= point[1] and vertices[i + 1, 1] > point[1]) or (vertices[i, 1] > point[1] and vertices[i + 1, 1] <= point[1])):	# upward crossing
	# 		intersect = (point[1] - vertices[i, 1]) / (vertices[i + 1, 1] - vertices[i, 1])
	# 		if (point[0] < vertices[i, 0] + intersect * (vertices[i + 1, 0] - vertices[i, 0])):	# x-val of point is to the left of the intersect
	# 			crossings += 1	# valid crossing where y = point.y is to the right of point.x
	#
	# return numpy.mod(crossings, 2) < 1


def RotatorToVector(pitch, yaw):
	"""
	Converts a rotator to a unit vector in its direction. See unreal engine's FRotator::Vector() function
	@param pitch:	float, in degrees
	@param yaw:		float, in degrees
	@return:
	"""

	pitchSin = numpy.sin(numpy.radians(pitch))
	pitchCos = numpy.cos(numpy.radians(pitch))
	yawSin = numpy.sin(numpy.radians(yaw))
	yawCos = numpy.cos(numpy.radians(yaw))

	return numpy.array([pitchCos * yawCos, pitchCos * yawSin, pitchSin])


def VectorToRotator(x, y, z):
	"""
	Converts a (x, y, z) view vector to a rotator. See Unreal's FVector::Rotator()
	Roll will be set to 0
	@param x:
	@param y:
	@param z:
	@return:
	"""
	yaw = numpy.arctan2(y, x) * 180 / numpy.pi
	pitch = numpy.arctan2(z, numpy.sqrt(x * x + y * y)) * 180 / numpy.pi
	roll = 0
	return [pitch, roll, yaw]


def RotatorsToVectors(rotators):
	"""
	Like RoatorToVector, but does it on many
	@param rotators: 	[n x 2 or 3] array of either [pitch, yaw] or [pitch, roll, yaw]
	@return: 	[n x 3] view vectors
	"""
	out = numpy.zeros([rotators.shape[0], 3])
	yawIndex = 1 if rotators.shape[1] == 2 else 2
	for i in range(rotators.shape[0]):
		out[i, :] = RotatorToVector(rotators[i, 0], rotators[i, yawIndex])
	return out


def VectorsToRotators(vectors):
	"""
	Like VectorToRotator, bu does it oon many
	@param vectors: [n x 3]
	@return: [n x 3] rotators
	"""
	out = numpy.zeros_like(vectors)
	for i in range(vectors.shape[0]):
		out[i, :] = VectorToRotator(vectors[i, 0], vectors[i, 1], vectors[i, 2])
	return out


def DistanceBetweenPointAndPolygon(point, polygon):
	"""
	Gets the distance between the point and the closest edge of the polygon
	@param point:		[x, y] of point
	@param polygon:		[n x 2] array of polygon points
	@return:	float, distance between the point and closest edge on the polygon
	"""

	point = numpy.array(point)
	polygon = numpy.array(polygon)

	polygon[:, 0] -= point[0]
	polygon[:, 1] -= point[1]

	distance = numpy.sum(polygon ** 2)
	for edge in range(len(polygon.shape[0])):
		point1 = polygon[edge, :]
		point2 = polygon[(edge + 1) % polygon.shape[0], :]
		d = numpy.linalg.norm(numpy.cross(point2 - point1, point1)) / numpy.linalg.norm(point2 - point1)
		if d < distance:
			distance = d
	return distance


def DistanceFromLineSegmentToPoint(start, end, point):
	"""
	Calculates the distance from a point to a line _segment_ and not a line of
	infinite length
	@param start: 	tuple<float, float>, one end of the line segment
	@param end: 	tuple<float, float>, other end of the segment
	@param point: 	tuple<float, float>, the point
	@return: float, distance
	"""
	x1 = start[0]
	y1 = start[1]
	x2 = end[0]
	y2 = end[1]
	x3 = point[0]
	y3 = point[1]
	px = x2 - x1
	py = y2 - y1

	norm = px * px + py * py

	u = ((x3 - x1) * px + (y3 - y1) * py) / float(norm)

	if u > 1:
		u = 1
	elif u < 0:
		u = 0

	x = x1 + u * px
	y = y1 + u * py

	dx = x - x3
	dy = y - y3

	return (dx * dx + dy * dy) ** .5


def GeneratePolarBinPoints(minDistance: float, maxDistance: float, distanceBins: int, angleBins: int,
						   names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Makes generic bin points in polar space
	@param minDistance: 	float, min distance of bin edge
	@param maxDistance: 	float, max distance of bin edge
	@param distanceBins: 	int, number of distance bins
	@param angleBins: 		int, number of angle bins
	@param names:			return names for each of the bins instead of the values?
	@return: points for bin corners in polar space
	"""
	distanceBinEndpoints = numpy.geomspace(minDistance, maxDistance, distanceBins)
	angleBinSize = TWO_PI / angleBins
	angleBinEndpoints = numpy.zeros(angleBins)
	angleBinEndpoints[0] = TWO_PI - angleBinSize / 2  # start from view and the bin angles go clockwise so the
	for i in range(1, angleBins):  # angles start at 2 pi and down downwards
		angleBinEndpoints[i] = angleBinEndpoints[i - 1] - angleBinSize
	distancePoints, anglePoints = numpy.meshgrid(distanceBinEndpoints, angleBinEndpoints)
	distancePoints = distancePoints.reshape([1, -1]).squeeze()
	anglePoints = anglePoints.reshape([1, -1]).squeeze()
	points = numpy.vstack((anglePoints, distancePoints)).transpose()  # polar points
	if names:
		names = []
		for i in range(points.shape[0]):
			names.append('Angle {:.2f} Distance {}'.format(points[i, 0], int(points[i, 1])))
		return names

	return points


def GenerateHardBinPoints(minDistance, maxDistance, distanceBins, angleBins, position = None, view = None):
	"""
	Generate points for hard bin vertices. Bins are such that the first bin is
	_centered_ on the view vector. If position or view is none, then the points are egocentric.
	@param minDistance: 	float, min distance of bin edge
	@param maxDistance: 	float, max distance of bin edge
	@param distanceBins: 	int, number of distance bins
	@param angleBins: 		int, number of angle bins
	@param position:		tuple<float, float>, position of subject
	@param view:			tuple<float, float>, view vector of subject
	@return:	[n x 2] points in cartesian coordinates
	"""
	points = GeneratePolarBinPoints(minDistance, maxDistance, distanceBins, angleBins)

	if (position is None) or (view is None):
		return polar2cart(points)
	else:	# have info to move to allocentric reference frame
		view = cart2polar(view)
		rotation = numpy.pi / 2  # up is the canonical direction, so the angle 0 needs to be rotated
		rotation += view[0] - numpy.pi / 2  # get difference
		points[:, 0] += rotation  # rotate to canonical directions

		points = polar2cart(points)  # convert to cartesian points
		points[:, 0] += position[0]  # move to viewer position
		points[:, 1] += position[1]

		return points


def MakeBinPolygons(points: numpy.ndarray, angleBins: int, distanceBins: int,
					center: numpy.ndarray = numpy.array([0, 0])) -> List[List[Polygon]]:
	"""
	Uses bin points to make shapely polygons for bins
	@param points: 			array of cartesian point positions
	@param angleBins: 		int, number of angle bins
	@param distanceBins:	int, number of distance bins
	@param center:			2d array, center of bins
	@return:	List<List<Polygon>> indexed as bins[angle][distance]
	"""
	bins = []
	for a in range(angleBins):
		bins.append([])
	for a in range(angleBins):  # a is clockwise-most side of the bin
		for d in range(distanceBins):  # d is the far side of the bin
			binVertices = []
			if (d == 0):
				binVertices.append(center)
				binVertices.append(points[a * distanceBins, :])
				binVertices.append(points[(a - 1) * distanceBins, :])
			else:
				binVertices.append(points[a * distanceBins + d - 1, :])
				binVertices.append(points[a * distanceBins + d, :])
				binVertices.append(points[(a - 1) * distanceBins + d, :])
				binVertices.append(points[(a - 1) * distanceBins + d - 1, :])
			bins[a].append(Polygon(binVertices))
	return bins