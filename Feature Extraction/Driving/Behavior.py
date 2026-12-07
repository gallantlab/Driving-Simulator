# Behavioral measures
from os import path

import numpy
from typing import List, Optional, Callable, Tuple

from .NavigationDemoLogParser import NavigationDemoLogParser

folder = path.split(__file__)[0]
NAVMESH = numpy.load(path.join(folder, 'navmesh.npy'))
NAVMESH_FLAT = NAVMESH.copy()	# like navmesh, but does not contain speed info, i.e. all streets are equal
NAVMESH_FLAT[NAVMESH_FLAT < 1000] = 1


def GetPathOptimalities(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, useTicks: bool = False,
						navmesh: [numpy.ndarray, List[numpy.ndarray]] = [NAVMESH, NAVMESH_FLAT],
						floor: bool = False) -> List[float]:
	"""
	Computs path optimalities for all segments in a parser
	@param parser:		parser object
	@param nTRs:		number of TRs, if None will use the parser's recorded value
	@param useTicks:	use tick values instead of TRs? Useful for outside scanner recordings
	@param navmesh:		navmesh(s) to use
	@param floor:		floor the optimalities at 1?
	@return: list of path optimalities for each segment
	"""
	segments = GetNavigationalSegments(parser, nTRs, useTicks)
	return [ComputePathOptimality(segment, navmesh, floor = floor) for segment in segments]


def GetNavigationalSegments(parser: NavigationDemoLogParser, nTRs: Optional[int] = None,
							useTicks: bool = False) -> List[numpy.ndarray]:
	"""
	Given a parser, gets the player's positions split by navigational segments
	@param parser:		parser object
	@param nTRs:		number of TRs, if None will use the parser's recorded value
	@param useTicks:	use tick values instead of TRs? Useful for outside scanner recordings
	@return:	list of positions in [time x x,y]
	"""
	if (nTRs is None):
		nTRs = parser.nTRs
	segments = parser.GetIsSegment(nTRs).squeeze()
	positions = parser.GetPlayerPositions(nTRs)
	if (useTicks):
		segments = numpy.array(parser.destinations) > -1
		segments = segments.astype(numpy.int32)
		positions = numpy.array(parser.playerPosition)
		nTRs = positions.shape[0]
	starts = []
	if (segments[0] > 0):
		starts.append(0)
	ends = []
	for i in range(1, nTRs):
		if (segments[i] > segments[i - 1]):
			starts.append(i)
		elif (segments[i] < segments[i - 1]):
			ends.append(i)
	if (len(ends) < len(starts)):	# case when the last TR is inside a segment
		ends.append(nTRs - 1)

	out = []
	for i in range(len(ends)):
		if (starts[i] == ends[i]):
			continue
		out.append(positions[starts[i]:ends[i], :2])	# discard Z info
	return out


def GetDistanceTravelled(segment: numpy.ndarray) -> float:
	"""
	Gets the distance travelled along the segment, given positions by TR
	@param segment: [time x 2] position array
	@return: distance traversed
	"""
	diffs = numpy.diff(segment[:, :2], axis = 0)
	return numpy.sqrt(numpy.power(diffs, 2).sum(1)).sum()


def ConvertToNavmeshCoordinates(positions):
	"""
	Converts coordinates from the map to the one used in the navmesh
	@param positions: [n x 2] array of positions
	@return: [n x 2] array of positions
	"""
	out = positions.copy()
	out /= 32.86
	out[:, 0] += 2187
	out[:, 1] += 3055
	out /= 12
	return out.astype(numpy.int32)


def GetPlayerAndAStarPaths(segment: numpy.ndarray, navmesh: [numpy.ndarray, List[numpy.ndarray]] = [NAVMESH, NAVMESH_FLAT],
						   coordinateConvert: Optional[Callable] = None) -> [numpy.ndarray, numpy.ndarray]:
	"""
	Gets the player path and A* path in the same coordinate system
	@param segment:				segment in regular unreal coordinates travelled by subject
	@param navmesh:				navmesh of map, default is TownMedium
	@param coordinateConvert:	method to convert from unreal coordinates to navmesh coordinates
	@return: player path, A* path
	"""

	if (coordinateConvert is None):
		coordinateConvert = ConvertToNavmeshCoordinates

	convertedCoords = coordinateConvert(segment)
	start = tuple(convertedCoords[0, :])
	end = tuple(convertedCoords[-1, :])

	return convertedCoords, AStarSearch(navmesh, start, end)


def ComputePathOptimality(segment: numpy.ndarray, navmesh: [numpy.ndarray, List[numpy.ndarray]] = [NAVMESH, NAVMESH_FLAT],
						  coordinateConvert: Optional[Callable] = None, floor = True) -> float:
	"""
	Gets the path optimality measure for a segment. The optimality measure is the ratio
	of the segment that the subject travelled and the best path as determined by A*.
	So the best value is 1, and anything bigger is suboptimal
	@param segment:				segment in regular unreal coordinates travelled by subject
	@param navmesh:				navmesh of map, default is TownMedium
	@param coordinateConvert:	method to convert from unreal coordinates to navmesh coordinates
	@param floor:				floor the value at 1?
	@return:
	"""
	playerPath, optimalPath = GetPlayerAndAStarPaths(segment, navmesh, coordinateConvert)

	optimalDistance = GetDistanceTravelled(optimalPath)
	playerDistance = GetDistanceTravelled(playerPath)

	optimality = playerDistance / optimalDistance
	if (optimality < 0.925):
		print('Warning: optimality is below threshold at {:.4f}'.format(optimality))
	return optimality if ((optimality > 1) or (not floor)) else 1


class AStarMetric:
	"""
	Heuristic functions for AStar search.
	All functions have the signature
		float Function(tuple<int, int>, tuple<int, int>, numpy.ndarray)
	"""
	@staticmethod
	def Beeline(start: Tuple[int, int], end: Tuple[int, int]) -> float:
		"""
		Beeline distances
		@param start:
		@param end:
		@return:
		"""
		return ((start[0] - end[0]) ** 2 + (start[1] - end[1]) ** 2) ** 0.5

	@staticmethod
	def Manhattan(start: Tuple[int, int], end: Tuple[int, int]) -> float:
		"""
		Manhattan distance
		@param start:
		@param end:
		@return:
		"""
		return (abs(start[0] - end[0]) + abs(start[1] - end[1]))


class AStarHeuristic:
	"""
	Callable heuristic objects used for AStar search. Uses a normal distance metric and a navmesh.
	If no navmesh is given, it's just the distance between the points using the metric. If a navmesh
	is given, it's the distance between the points multiplied by the penalty at the start. If a radius
	is given along with the navmesh, it's the lowest navmesh-multiplied distance in the neighborhood
	of the start point. The neighborhood lowest gives the heuristic the ability to look more than
	one step shead
	"""
	def __init__(self, metric: Callable[[Tuple[int, int], Tuple[int, int]], float] = AStarMetric.Beeline,
				 navmesh: Optional[numpy.ndarray] = None, radius: int = 0):
		"""
		Constructor
		@param metric:	metric to use for measure distance
		@param navmesh:	navmesh to use if available
		@param radius:	size of nighborhood to check
		"""
		self.metric = metric
		self.navmesh = navmesh
		self.radius = radius if radius >= 0 else 0

	def __call__(self, start: Tuple[int, int], end: Tuple[int, int]):
		"""
		Gets the heuristic distance from the start to the end
		@param start:
		@param end:
		@return:
		"""
		if (self.navmesh is None):
			return self.metric(start, end)
		if (self.radius == 0):
			return self.metric(start, end) * self.navmesh[start[1], start[0]]

		minValue = numpy.inf
		for i in range(-self.radius, self.radius + 1):
			for j in range(-self.radius, self.radius + 1):
				if (i ** 2 + j ** 2 < self.radius ** 2):
					point = (start[0] + i, start[1] + j)
					value = self.metric(point, end) * self.navmesh[point[1], point[0]]
					if (value < minValue):
						minValue = value
		return minValue + self.metric(start, end) * self.navmesh[start[1], start[0]]


def AStarSearch(navmesh: [numpy.ndarray, List[numpy.ndarray]], start: Tuple[int, int], end: Tuple[int, int],
				heuristic: Callable[[Tuple[int, int], Tuple[int, int]], float] = AStarHeuristic(AStarMetric.Beeline, NAVMESH_FLAT, 2),
				metric: Callable[[Tuple[int, int], Tuple[int, int]], float] = AStarMetric.Beeline) -> numpy.ndarray:
	"""
	Bidirectional AStar navigation search through a navmesh. Searches both ways because A* is not symmetric
	@param navmesh: 	2d array, each element is the cost of stepping on that element, can pass multiple and will return shortest from any navmesh
	@param start: 		tuple<int, int>, start square
	@param end: 		tuple<int, int>, end square
	@param heuristic:	float Function(tuple<int, int>, tuple<int, int>), distance heuristic function
	@param metric:		float Function(tuple<int, int>, tuple<int, int>), actual distance function
	@return: path from start to end
	"""

	forwardPath = AStarSearchOneWay(navmesh, start, end, heuristic, metric)
	forwardLength = GetDistanceTravelled(forwardPath)

	reversePath = AStarSearchOneWay(navmesh, end, start, heuristic, metric)[::-1, :]
	reverseLength = GetDistanceTravelled(reversePath)

	return forwardPath if forwardLength <= reverseLength else reversePath


def AStarSearchOneWay(navmesh: [numpy.ndarray, List[numpy.ndarray]], start: Tuple[int, int], end: Tuple[int, int],
					  heuristic: Callable[[Tuple[int, int], Tuple[int, int]], float] = AStarHeuristic(AStarMetric.Beeline, NAVMESH_FLAT, 2),
					  metric: Callable[[Tuple[int, int], Tuple[int, int]], float] = AStarMetric.Beeline) -> numpy.ndarray:
	"""
	Unidirectional AStar navigation search through a navmesh
	@param navmesh: 	2d array, each element is the cost of stepping on that element, can pass multiple and will return shortest from any navmesh
	@param start: 		tuple<int, int>, start square
	@param end: 		tuple<int, int>, end square
	@param heuristic:	float Function(tuple<int, int>, tuple<int, int>), distance heuristic function
	@param metric:		float Function(tuple<int, int>, tuple<int, int>), actual distance function
	@return: path from start to end
	"""

	if (type(navmesh) == list):
		paths = [AStarSearchOneWay(mesh, start, end, heuristic, metric) for mesh in navmesh]
		shortestLength = numpy.inf
		shortestPath = None
		for path in paths:
			if (GetDistanceTravelled(path) < shortestLength):
				shortestLength = GetDistanceTravelled(path)
				shortestPath = path
		return shortestPath

	cameFrom = numpy.zeros_like(navmesh, dtype = numpy.int32) - 1 # easiest way to each point (direction indicators in each element)
	costToHere = numpy.ones_like(navmesh) * len(navmesh)		# cost to get to each point from start
	costToGoal = numpy.ones_like(navmesh) * len(navmesh)		# estimated cost from each point to the goal
	costToHere[start[0], start[1]] = 0
	costToGoal[start[0], start[1]] = 0

	evaluatedPoints = set()									# points already evaluated
	nextPoints = [(start, costToGoal[start[0], start[1]])]	# points to evaluate on next, and their estimated cost to goal

	neighbors = [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]

	while len(nextPoints) > 0:
		nextPoints.sort(key = lambda element: element[1])	# sort by estimated cost

		bestNextStep = nextPoints.pop(0)[0]
		if (bestNextStep == end):
			path = []
			point = end
			while cameFrom[point[0], point[1]] >= 0:
				path.append((point[0], point[1], costToHere[point[0], point[1]]))
				neighbor = neighbors[cameFrom[point[0], point[1]]]
				point = (point[0] - neighbor[0], point[1] - neighbor[1])
			path.append((start[0], start[1], 0))
			return numpy.array(path[::-1])

		evaluatedPoints.add(bestNextStep)
		for i in range(8):
			neighbor = neighbors[i]
			point = (bestNextStep[0] + neighbor[0], bestNextStep[1] + neighbor[1])
			if point in evaluatedPoints:
				continue
			evaluatedPoints.add(point)

			# outside map
			if (point[0] < 0) or (point[0] >= navmesh.shape[0]):
				continue
			if (point[1] < 0) or (point[1] >= navmesh.shape[1]):
				continue

			cost = costToHere[bestNextStep[0], bestNextStep[1]] + metric(bestNextStep, point) + navmesh[point[1], point[0]]

			cameFrom[point[0], point[1]] = i
			costToHere[point[0], point[1]] = cost
			costToGoal[point[0], point[1]] = cost + heuristic(point, end)

			if ((point not in [element[0] for element in nextPoints])):
				nextPoints.append((point, heuristic(point, end)))



def FindClosestRoad(navmesh: numpy.ndarray, start: Tuple[int, int], end: Tuple[int, int]):
	"""
	Find the closest road point, given any point, uses the end point to determine
	which road point to pick if multiple are close
	@param navmesh:		navmesh to use this on
	@param start:		start coordinate
	@param end:			where we eventually want to end up
	@return path to the closest road
	"""
	point = start

	if navmesh[point[0], point[1]] < 1000:  # already is on road
		return [point]
	cameFrom = numpy.zeros([navmesh.shape[0], navmesh.shape[1], 2], dtype = numpy.int32) - 1
	cameFrom[point[0], point[1], :] = point
	hasBeenChecked = numpy.zeros_like(navmesh, dtype = numpy.int32)
	hasBeenChecked[point[0], point[1]] = 1
	nextPoints = []  # points to evaluate on next

	neighbors = [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]

	for i in range(8):
		neighbor = neighbors[i]
		nextPoint = (point[0] + neighbor[0], point[1] + neighbor[1])
		nextPoints.append(nextPoint)
		cameFrom[nextPoint[0], nextPoint[1]] = point

	canAddPoints = True

	candidateRoadPoints = []

	while len(nextPoints) > 0:
		pointToCheck = nextPoints.pop(0)

		# this is to check whether multiple road points are found on the same pass
		# and if so, we'll pick the point that is the closer to the destination
		if (navmesh[pointToCheck[1], pointToCheck[0]] < 1000):
			candidateRoadPoints.append(pointToCheck)
			canAddPoints = False

		if canAddPoints:
			for i in range(8):
				neighbor = neighbors[i]
				nextPoint = (pointToCheck[0] + neighbor[0], pointToCheck[1] + neighbor[1])
				if (cameFrom[nextPoint[0], nextPoint[1], 0] < 0):
					nextPoints.append(nextPoint)
					cameFrom[nextPoint[0], nextPoint[1], :] = pointToCheck

	closestDistance = numpy.inf
	closestPoint = None
	closestToStart = numpy.inf
	for point in candidateRoadPoints:
		if (AStarMetric.Beeline(point, end) < closestDistance and AStarMetric.Beeline(point, start) <= closestToStart):
			closestToStart = AStarMetric.Beeline(point, start)
			closestDistance = AStarMetric.Beeline(point, end)
			closestPoint = point

	sequence = [closestPoint]
	nextPoint = closestPoint
	while cameFrom[nextPoint[0], nextPoint[1], 0] > 0:
		sequence.append((cameFrom[nextPoint[0], nextPoint[1], :]))
		nextPoint = cameFrom[nextPoint[0], nextPoint[1], :]
		if (nextPoint[0] == start[0] and nextPoint[1] == start[1]):
			break
	return numpy.array(sequence)