from __future__ import print_function

import sys
import math
import unicodedata

import xmltodict
import matplotlib.pyplot as plt

if sys.version_info[0] >= 3:  # python 3
	unicode = str

# roads that are actually roads
roadTypes = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential',
			 'service', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link', 'living_street',
			 'pedestrian', 'road']


class Units:
	"""
	Enum for haversine calculations
	"""
	Miles = 3958.761
	Kilometers = 6371.008
	NauticalMile = 3440.069
	Feet = 2.090226e7
	Hammer = 3.344361e8


def Haversine(lon1, lat1, lon2, lat2, unit=Units.Miles):
	"""
	Calculates the great circle distance between two points specified by decimal degrees
	@param lon1: 	float, longitude of 1st point
	@param lat1: 	float, latitude of 1st point
	@param lon2: 	float, longitude of 2nd point
	@param lat2: 	float, latitude of 2nd point
	@param unit:	Unit, units to use
	@return:	    float, distance
	"""
	lon1, lat1, lon2, lat2 = map(math.radians, [lon1, lat1, lon2, lat2])
	# haversine formula
	dlon = lon2 - lon1
	dlat = lat2 - lat1
	a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
	c = 2 * math.asin(math.sqrt(a))
	return c * unit


class Path:
	"""
	A list of nodes, plus the name for this path
	"""
	def __init__(self, name, nodes, length=None, nodePositions=None):
		"""
		Cosntructor
		@param name:			str, road name
		@param nodes: 			list<int>, nodes that this path passes through
		@param length:			float?, length of this path within map bounds
		@param nodePositions:	dict<int, tuple<float, float>>?, node positions
		"""
		self.name = name
		self.nodes = nodes
		self.length = length
		self.segmentLengths = []	# lengths of segments between nodes along this path
		self.nodePositions = nodePositions

	def DirectionFrom(self, origin):
		"""
		Gets the node you are facing on this path
		@param origin: 	int, node id behind you
		@return: 	int
		"""
		if origin == self.nodes[0]:
			return self.nodes[-1]
		elif origin == self.nodes[-1]:
			return self.nodes[0]
		else:
			raise ValueError('{} not a terminal node'.format(origin))

	def InterpolateToPosition(self, distanceFromEnd, origin):
		"""
		Interpolates a distance along this path from one end back to 2D-coordinates
		@param distanceFromEnd: 	float, distance along this path from origin
		@param origin: 				int, node ID of the end to use as reference
		@return: 	                tuple<float, float>, interpolated 2D position
		"""
		if self.nodePositions is None:
			raise RuntimeError('Coordinates of nodes are unknown')

		cumulativeLength = 0
		segmentIndex = 0
		if origin == self.nodes[0]:
			for i in range(len(self.segmentLengths)):
				cumulativeLength += self.segmentLengths[i]
				if cumulativeLength >= distanceFromEnd:
					remainder = cumulativeLength - distanceFromEnd
					firstNode = self.nodes[i + 1]
					secondNode = self.nodes[i]
					segmentIndex = i
					break
		elif origin == self.nodes[-1]:
			for i in range(len(self.segmentLengths) - 1, -1, -1):
				cumulativeLength += self.segmentLengths[i]
				if cumulativeLength >= distanceFromEnd:
					remainder = cumulativeLength - distanceFromEnd
					firstNode = self.nodes[i]
					secondNode = self.nodes[i + 1]
					segmentIndex = i
					break
		else:
			raise ValueError('{} not a terminal node'.format(origin))

		# remainder is the length from firstNode
		fraction = remainder / self.segmentLengths[segmentIndex]
		dX = self.nodePositions[secondNode][0] - self.nodePositions[firstNode][0]
		dY = self.nodePositions[secondNode][1] - self.nodePositions[firstNode][1]

		return [self.nodePositions[firstNode][0] + dX * fraction,
				self.nodePositions[firstNode][1] + dY * fraction]

	def InterpolateOrientation(self, distanceFromEnd, origin):
		"""
		Gets the heading direction along this path at a location facing a particular direction
		@param distanceFromEnd: 	float, distance along this path from origin
		@param origin: 				int, node ID of the end to use as a reference
		@return: 	                float, heading in rads, 0 is east
		"""
		if self.nodePositions is None:
			raise RuntimeError('Coordinates of nodes are unknown')

		cumulativeLength = 0
		if origin == self.nodes[0]:
			for i in range(len(self.segmentLengths)):
				cumulativeLength += self.segmentLengths[i]
				if cumulativeLength >= distanceFromEnd:
					firstNode = self.nodes[i + 1]
					secondNode = self.nodes[i]
					break
		elif origin == self.nodes[-1]:
			for i in range(len(self.segmentLengths) - 1, -1, -1):
				cumulativeLength += self.segmentLengths[i]
				if cumulativeLength >= distanceFromEnd:
					firstNode = self.nodes[i]
					secondNode = self.nodes[i + 1]
					break
		else:
			raise ValueError('{} not a terminal node'.format(origin))

		dx = self.nodePositions[firstNode][0] - self.nodePositions[secondNode][0]
		dy = self.nodePositions[firstNode][1] - self.nodePositions[secondNode][1]

		return math.atan2(dy, dx) % (math.pi * 2)

	def __repr__(self):
		"""
		Pretty print representation.
		"""
		return "Path(name='%s', nodes=%s, length=%f, ...)" % (self.name, self.nodes, self.length)


class OpenStreetMap:
	"""
	Class for parsing OpenStreetMap style XML files to a graph-y thing.
	"""
	def __init__(self, OSMfile, isLatLong = True, process = False):
		"""
		Constructor
		@param OSMfile:		str, OSM XML file
		@param isLatLong:	bool, the values are actually longitude and latitudes
		@param process:		bool, attempt to clean things up after parsing?
		"""
		self.OSMfileName = OSMfile
		self.nodes = None							# OSM nodes, i.e. points in the world
		self.paths = None							# dict<int, Path>, OSM ways that are roads, i.e. a sequence of nodes
		self.intersectionNames = None				# dict<int, list<str>>, Road intersection names, a subset of nodes where node ID is key, and the value is a list of the roads names that go through this intersection
		self.intersections = None					# dict<int, list<tuple<int, float>>>, Road intersections, node ID is key, and the values are tuples of paths ID and their orientation from this intersection
		self.intersectionPaths = None				# dict<int, list<int>>, like intersections, but only has IDs and not orientations
		self.maxNodeID = 0							# id counters
		self.maxPathID = 0
		self.isLatLong = isLatLong					# flag for how distances should be calculated
		self.process = process						# flag for whether to try to sanitize things after parsing, e.g. split paths, etc

		# boundaries of this map
		self.minLat = None
		self.maxLat = None
		self.minLong = None
		self.maxLong = None

		self.intersectionsFound = False
		self.joined = False

		self.Parse()
		if self.process:
			self.SplitPaths()
		self.CalculatePathLengths()
		for pathID in self.paths.keys():
			self.paths[pathID].nodePositions = self.nodes

	@property
	def nNodes(self):
		"""
		Number of nodes
		@return:
		"""
		return len(self.nodes.keys()) if self.nodes is not None else 0

	@property
	def nPaths(self):
		"""
		Number of paths
		@return:
		"""
		return len(self.paths.keys()) if self.paths is not None else 0

	@property
	def nIntersections(self):
		"""
		Number of intersectionNames
		@return:
		"""
		return len(self.intersectionNames.keys()) if self.intersectionNames is not None else 0

	def Parse(self):
		"""
		Actually parses the file
		@return:
		"""
		OSMfile = open(self.OSMfileName, 'r')
		mapString = OSMfile.read()
		OSMfile.close()

		mapXML = xmltodict.parse(mapString)
		if 'osm' not in mapXML.keys():				# root element of OSM files
			raise TypeError('{} is not a OSM file'.format(self.OSMfileName))

		# check units
		if '@units' in mapXML['osm'].keys():
			if mapXML['osm']['@units'] == 'hammer':
				self.isLatLong = False

		nodes = mapXML['osm']['node']
		ways = mapXML['osm']['way']

		bounds = mapXML['osm']['bounds']
		self.minLat = float(bounds['@minlat'])
		self.maxLat = float(bounds['@maxlat'])
		self.minLong = float(bounds['@minlon'])
		self.maxLong = float(bounds['@maxlon'])

		self.nodes = {}
		self.paths = {}

		nodesToKeep = []							# list of all nodes used in roads
		for way in ways:							# parse all the ways first to construct of list of nodes used
			# look through tags and only parse the ones that are roads
			isRoad = False
			if 'tag' not in way.keys():				# skip untagged ways
				continue
			if type(way['tag']) == list:
				tags = way['tag']
			else:
				tags = [way['tag']]
			roadName = None
			for tag in tags:
				if tag['@k'] == u'highway':			# roads are 'highway's
					if tag['@v'] in roadTypes:
						isRoad = True
				if tag['@k'] == u'name':			# store road name also
					roadName = tag['@v']
				if tag['@k'] == u'junction':		# junctions are not names, and unnamed roads are skipped. fix that
					if tag['@v'] in [u'roundabout', u'circular']:
						roadName = 'Roundabout'
					else: # jughandles and filters, super uncommon methinks
						roadName = 'Junction'
			if not isRoad or roadName is None:		# unnamed paths are skipped
				continue

			roadName = unicodedata.normalize("NFKD", unicode(roadName))	# correct for unicode chars

			wayID = int(way['@id'])
			self.maxPathID = max([self.maxPathID, wayID])
			theseNodes = []
			for i in range(len(way['nd'])):
				nodeID = int(way['nd'][i]['@ref'])
				theseNodes.append(nodeID)
				if nodeID not in nodesToKeep:
					nodesToKeep.append(nodeID)

			self.paths[wayID] = Path(roadName, theseNodes)

		for node in nodes:							# parse all nodes
			nodeID = int(node['@id'])
			if nodeID not in nodesToKeep:
				continue

			latitude = float(node['@lat'])
			longitude = float(node['@lon'])

			self.maxNodeID = max([self.maxNodeID, nodeID])
			# treat longitude as X and latitude as Y
			self.nodes[nodeID] = (longitude, latitude)

	def FindIntersections(self):
		"""
		Finds which nodes are intersections
		@return:
		"""
		if self.intersectionsFound:
			return

		self.intersectionNames = {}
		nodeCounts = {}
		for pathID in self.paths.keys():
			for node in self.paths[pathID].nodes:
				if node not in nodeCounts.keys():
					nodeCounts[node] = [pathID]
				else:
					if (pathID not in nodeCounts[node]):	# prevent the same path from being counted
						nodeCounts[node].append(pathID)

		for node in nodeCounts.keys():
			if len(nodeCounts[node]) > 1:
				self.intersectionNames[node] = []
				for path in nodeCounts[node]:
					if self.paths[path].name not in self.intersectionNames[node]:
						self.intersectionNames[node].append(self.paths[path].name)

		# cases where the road is a dead end
		for path in self.paths.values():
			nodes = [path.nodes[0], path.nodes[-1]]
			for node in nodes:
				if node not in self.intersectionNames.keys():
					self.intersectionNames[node] = path.name

		self.intersectionsFound = True

	def SplitPaths(self):
		"""
		Some of the paths may have intersections in the middle; break the paths down such that each individual path always start
		and end with a intersection node, but does not have a intersection node in the middle.
		@return:
		"""
		if self.intersectionNames is None:
			self.FindIntersections()

		self.intersections = {}

		# split paths
		for pathID in list(self.paths.keys()):
			path = self.paths[pathID]
			if len(path.nodes) < 3:	# 2 points? def does not contain intersection
				continue

			intersectionsOnPath = []
			for i in range(len(path.nodes)):
				if path.nodes[i] in self.intersectionNames.keys():
					intersectionsOnPath.append(i)

			if len(intersectionsOnPath) < 3:	# only start and end are intersections
				continue

			for i in range(len(intersectionsOnPath) - 1):
				self.maxPathID += 1		# next unique ID
				start = intersectionsOnPath[i]
				end = intersectionsOnPath[i + 1] + 1	# inclusive of the end
				self.paths[self.maxPathID] = Path(path.name, path.nodes[start:end])

			# now that the individual segments are stored, delete the original
			del self.paths[pathID]

		# fill out intersections
		for pathID in self.paths.keys():
			node1 = self.paths[pathID].nodes[0]
			node2 = self.paths[pathID].nodes[-1]

			if node1 not in self.intersections.keys():
				self.intersections[node1] = [pathID]
				self.intersectionNames[node1] = [self.paths[pathID].name]
			else:
				self.intersections[node1].append(pathID)
				self.intersectionNames[node1].append(self.paths[pathID].name)

			if node2 not in self.intersections.keys():
				self.intersections[node2] = [pathID]
				self.intersectionNames[node2] = [self.paths[pathID].name]
			else:
				self.intersections[node2].append(pathID)
				self.intersectionNames[node2].append(self.paths[pathID].name)

		# add the terminal nodes at the edge of the map in as "intersectionNames" to which only one path is attached
		for pathID in self.paths.keys():
			nodes = [self.paths[pathID].nodes[0], self.paths[pathID].nodes[-1]]
			for node in nodes:
				if node not in self.intersections.keys():
					self.intersectionNames[node] = [self.paths[pathID].name]
					self.intersections[node] = [pathID]

		# fix the spurious intersections
		self.JoinRoads()

		# remove duplicate entries in intersectionNames, which is no longer useful
		for intersection in self.intersectionNames.keys():
			self.intersectionNames[intersection] = list(set(self.intersectionNames[intersection]))

		# sort the intersections list such that the streets are listed in order of direction
		self.intersectionPaths = {}
		for intersection in self.intersections.keys():
			paths = []
			thisX = self.nodes[intersection][0]
			thisY = self.nodes[intersection][1]
			for path in self.intersections[intersection]:
				# direction to node one away from intersection
				nextNode = self.paths[path].nodes[1] if intersection == self.paths[path].nodes[0] else self.paths[path].nodes[-2]
				nextX = self.nodes[nextNode][0]
				nextY = self.nodes[nextNode][1]
				angle = math.atan2(nextY - thisY, nextX - thisX) % (2 * math.pi)
				paths.append((angle, path))
			paths.sort()
			for i in range(len(paths)):
				self.intersections[intersection][i] = [paths[i][1], paths[i][0]]
			self.intersectionPaths[intersection] = [path[1] for path in paths]

	def JoinRoads(self):
		"""
		So apparently the reason I'm getting weird spurious intersections is that the entire road might
		change IDs between blocks. So I need to search through and join the roads that are split into one
		@return:
		"""
		if not self.joined:	# this function depends on self.intersections to be a different class than the finished product
			spurious = []
			intersections = list(self.intersections.keys())
			for i in range(self.nIntersections):
				intersection = intersections[i]
				if len(self.intersections[intersection]) != 2:		# only intersections of size 2 can be spurious
					continue
				if self.intersectionNames[intersection][0] == self.intersectionNames[intersection][1]:	# only when the streets have the same name
					spurious.append(intersection)
					pathAID = self.intersections[intersection][0]
					pathBID = self.intersections[intersection][1]
					pathA = self.paths[pathAID]
					pathB = self.paths[pathBID]
					# two possibilities
					if pathA.nodes[-1] == pathB.nodes[0]:
						pathA.nodes += pathB.nodes[1:]
						IDtoDelete = pathBID
						IDtoKeep = pathAID
					else: # pathB.nodes[-1] == pathA.nodes[0]
						pathB.nodes += pathA.nodes[1:]
						IDtoDelete = pathAID
						IDtoKeep = pathBID
					# delete one ID and change all references to the other one
					del self.paths[IDtoDelete]
					for j in range(self.nIntersections):
						if j == i:
							continue
						otherIntersection = intersections[j]
						for k in range(len(self.intersections[otherIntersection])):
							if self.intersections[otherIntersection][k] == IDtoDelete:
								self.intersections[otherIntersection][k] = IDtoKeep
			for point in spurious:
				del self.intersectionNames[point]
				del self.intersections[point]
			self.joined = True

	def DistanceBetweenNodes(self, node1, node2):
		"""
		Calculates the straight line distance between two nodes
		@param node1: 	int, id of node 1
		@param node2: 	int, id of node 2
		@return: 	float, distance between the nodes
		"""
		if node1 not in self.nodes.keys() or node2 not in self.nodes.keys():
			raise AssertionError('Node ID not in map')

		if self.isLatLong:
			return Haversine(self.nodes[node1][0], self.nodes[node1][1], self.nodes[node2][0], self.nodes[node2][1])
		else:
			return math.sqrt((self.nodes[node1][0] - self.nodes[node2][0]) ** 2 + (self.nodes[node1][1] - self.nodes[node2][1]) ** 2)

	def ClosesNodeToPoint(self, long, lat, intersection=False):
		"""
		Returns the node ID that is closes to the provided location
		@param long: 			float
		@param lat: 			float
		@param intersection:	bool, look for intersectionNames only?
		@return: int
		"""
		closestDistance = 1e9
		closestNode = -1
		nodeList = self.nodes.keys() if not intersection else self.intersectionNames.keys()
		for node in nodeList:
			if self.isLatLong:
				d = Haversine(self.nodes[node][0], self.nodes[node][1], long, lat)
			else:
				d = math.sqrt((self.nodes[node][0] - long) ** 2 + (self.nodes[node][1] - lat) ** 2)
			if d < closestDistance:
				closestDistance = d
				closestNode = node
		return closestNode

	def CalculatePathLengths(self):
		"""
		Calculates all the path lengths in this map
		@return:
		"""
		for pathID in self.paths.keys():
			path = self.paths[pathID]
			path.length = 0
			for i in range(len(path.nodes) - 1):
				# only count subsegments where the nodes are inside the bounds
				if not (self.NodeInBound(path.nodes[i]) and self.NodeInBound(path.nodes[i + 1])):
					continue
				segment = self.DistanceBetweenNodes(path.nodes[i], path.nodes[i + 1])
				path.segmentLengths.append(segment)
				path.length += segment

	def NodeInBound(self, nodeID):
		"""
		Determine whether the given node falls within the bounds as specified by the OSM file
		@param nodeID:	int
		@return: bool
		"""
		lat = self.nodes[nodeID][1]
		lon = self.nodes[nodeID][0]
		if (lat < self.minLat) or (lat > self.maxLat) or (lon < self.minLong) or (lon > self.maxLong):
			return False
		else:
			return True

	def GetNextCrossStreet(self, node, path):
		"""
		Gets the next path that crosses the path from node. Eg. if node is (14th & 3rd), the path faced is uptown, this should return (15th)
		@param node:	int, node id
		@param path:	int, path id
		@return:
		"""
		if path not in self.intersectionPaths[node]:
			raise ValueError('Path {} does not include node {}'.format(path, node))

		nextNode = self.paths[path].nodes[-1] if node == self.paths[path].nodes[0] else self.paths[path].node[0]
		for nextPath in self.intersectionPaths[nextNode]:
			if nextPath.name != self.paths[path].name:		# assumes a different name is a cross road
				return nextPath

		raise LookupError('This line should not have been reached')

	def PathOrientationAt(self, nodeID, pathID):
		"""
		Get the path orientation at node, away from that node
		@param nodeID: 	int
		@param pathID: 	int
		@return: float, angle
		"""
		if pathID not in self.intersectionPaths[nodeID]:
			raise ValueError('Path {} not at node {}'.format(pathID, nodeID))
		for path in self.intersections[nodeID]:
			if path[0] == pathID:
				return path[1]

	def OrientationBetween(self, node1, node2):
		"""
		Given two nodes, gets the orientation of node2 FROM node1 in rads
		@param node1: 	int, node id
		@param node2: 	int, node id
		@return: float, rads orientation, 0 is east
		"""
		dx = self.nodes[node2][0] - self.nodes[node1][0]
		dy = self.nodes[node2][1] - self.nodes[node1][1]
		return math.atan2(dy, dx) % (2 * math.pi)

	def Save(self, fileName):
		"""
		Save this pared down version of the map
		@param fileName: 	str, name of map to save
		@return:
		"""
		out = {}
		out['osm'] = {}
		if not self.isLatLong:
			out['osm']['@units'] = 'hammer'
		nodes = []
		for nodeID in self.nodes.keys():
			nodes.append({'@id': str(nodeID), 'lon': str(self.nodes[nodeID][0]), 'lat': str(self.nodes[nodeID][1])})
		ways = []
		for pathID in self.paths:
			path = {}
			path['@id'] = pathID
			path['nd'] = []
			for i in range(len(self.paths[pathID].nodes)):
				path['nd'].append({'@ref': str(self.paths[pathID].nodes[i])})
			path['tag'] = [{'@k': 'highway', '@v': 'primary'},
						   {'@k': 'name', '@v': self.paths[pathID].name}]
			ways.append(path)
		out['osm']['node'] = nodes
		out['osm']['way'] = ways

		outFile = open(fileName, 'w')
		xmltodict.unparse(out, outFile, pretty=True)
		outFile.close()

	def Plot(self, ax=None, show=True, draw=False):
		"""
		Plot the map for debugging.
		"""
		if ax is None:
			ax = plt.gca()

		plt.gca().invert_yaxis()
		plt.axis('equal')

		# plot the nodes
		lon_list, lat_list = list(zip(*[v for k, v in self.nodes.items()]))
		ax.scatter(lon_list, lat_list, color='blue')

		# plot the paths
		for _, path in self.paths.items():
			lon_list, lat_list = list(zip(*[path.nodePositions[node] for node in path.nodes]))
			ax.plot(lon_list, lat_list, color='black', marker='.')

		if draw:
			plt.draw()
			plt.pause(0.0001)
		if show:
			plt.show()

		return ax
