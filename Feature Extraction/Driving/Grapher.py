from __future__ import print_function
import numpy

class Grapher:
	"""
	Reads the positions travelled in a map, along with some definition of a navigational graph,
	and labells the timepoints by position in this graph
	"""
	def __init__(self, vertexFileName, edgeFileName):
		"""
		Constructor

		@param vertexFileName:	str, name of csv file specifying coordinates for the vertices
		@param edgeFileName: 	str, name of csv file specifying edges in the graph
		"""
		self.vertexLocations = []			# tuples of x, y positions of vertices, i.e. intersections
		self.edges = []						# tuples specifying edge connectivity

		vertexFile = open(vertexFileName, 'r')
		edgeFile = open(edgeFileName, 'r')
		while True:	# read in vertices
			line = vertexFile.readline()
			if line == "":
				break
			tokens = line.split(',')
			self.vertexLocations.append((float(tokens[0]), float(tokens[1])))
		while True:	# read in edges
			line = edgeFile.readline()
			if line == "":
				break
			tokens = line.split(',')
			self.edges.append((int(tokens[0]) - 1, int(tokens[1]) - 1))	# - 1 because 1-indexing in lua-generated files

		self.nVertices = len(self.vertexLocations)
		self.nEdges = len(self.edges)

	def getClosestVertex(self, position):
		"""
		gets the closest vertex to any position
		@param position: 	tuple<float, float> of position
		@return: 			int, index of closest vertex
		"""
		closestDistance = 64000 ** 2
		closestIndex = -1
		for i in range(len(self.vertexLocations)):
			thisVertex = self.vertexLocations[i]
			distance = numpy.sqrt((thisVertex[0] - position[0]) ** 2 + (thisVertex[1] - position[1]) ** 2)
			if distance < closestDistance:
				closestDistance = distance
				closestIndex = i
		return closestIndex

	def getClosestDistance(self, position):
		"""
		gets the distance to the closest vertex
		@param position: 	tuple<float, float> of position
		@return: 			float, distance to closest vertex
		"""
		closestDistance = 64000 ** 2
		for i in range(len(self.vertexLocations)):
			thisVertex = self.vertexLocations[i]
			distance = numpy.sqrt((thisVertex[0] - position[0]) ** 2 + (thisVertex[1] - position[1]) ** 2)
			if distance < closestDistance:
				closestDistance = distance
		return closestDistance

	def isAtVertex(self, position, zone = 750):
		"""
		Checks if a position is within 500 units (one road-width) of a vertex
		@param position: 	tuple<float, float> of position
		@param zone:		float, how close to be considered close?
		@return:	bool, is this position in a vertex zone
		"""
		if self.getClosestDistance(position) < zone:
			return True
		else:
			return False

	def getVertexProximity(self, positions, zone = 750):
		"""
		Gets the vertex proximities at each time. If position is in a vertex zone, then value is vertex index;
		else the value is -1
		@param positions: 	[time x 2] array of positions
		@param zone:		float, how close to vertex for be considered there?
		@return: 			[time x 1] array of vertex indices
		"""
		vertices = numpy.ones([positions.shape[0]], dtype = numpy.int16) * -1
		for i in range(positions.shape[0]):
			if self.isAtVertex(positions[i, :], zone):
				vertices[i] = self.getClosestVertex(positions[i, :])
		return vertices

	def getLastVertex(self, positions, zone = 750):
		"""
		Parses the positions and returns the last vertex visited at every time point
		@param positions: 	[time x 2] array of positions
		@param zone:		float, how close to vertex for be considered there?
		@return:			[time x 1] array of last vertex visited
		"""

		vertexProximities = self.getVertexProximity(positions, zone)
		lastVertex = -1
		for i in range(1, vertexProximities.shape[0]):
			if vertexProximities[i] == -1:
				vertexProximities[i] = lastVertex
			else:
				lastVertex = vertexProximities[i]
		return vertexProximities

	def getNextVertex(self, positions, zone = 750):
		"""
		Gets the next vertex to be visited at every timepoint
		@param positions: 	[time x 2] array of positions
		@param zone:		float, how close to vertex to be considered there?
		@return:			[time x 1] array of next vertex to be visited
		"""
		vertexProximities = self.getVertexProximity(positions, zone)
		nextVertex = -1
		for i in reversed(range(vertexProximities.shape[0] - 1)):
			if vertexProximities[i] == -1:
				vertexProximities[i] = nextVertex
			else:
				nextVertex = vertexProximities[i]
		return vertexProximities

	def getLastVertexAsFeatures(self, positions, zone = 750):
		"""
		Like getLastVertex, but makes a feature matrix out of it instead

		@param positions:
		@param zone:
		@return:			[time x nVertices] matrix
		"""
		lastVertices = self.getLastVertex(positions, zone)
		featureMatrix = numpy.zeros([positions.shape[0], self.nVertices])
		for i in range(lastVertices.shape[0]):
			if (lastVertices[i] == -1):
				continue
			else:
				featureMatrix[i, lastVertices[i]] = 1
		return featureMatrix

	def getNextVertexAsFeatures(self, positions, zone = 750):
		"""
		Like getNextVertex, but makes a feature matrix out of it instead

		@param positions:
		@param zone:
		@return: 			[time x nVertices] matrix
		"""
		nextVertices = self.getNextVertex(positions, zone)
		featureMatrix = numpy.zeros([positions.shape[0], self.nVertices])
		for i in range(nextVertices.shape[0]):
			if (nextVertices[i] == -1):
				continue
			else:
				featureMatrix[i, nextVertices[i]] = 1
		return featureMatrix