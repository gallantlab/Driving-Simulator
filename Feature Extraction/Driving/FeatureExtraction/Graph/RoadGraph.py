from typing import Optional, Tuple, List, Set, Dict
import networkx
import numpy
from networkx.algorithms import shortest_paths as ShortestPaths
from sklearn.cluster import AgglomerativeClustering
from . import OSMParser
from .BinaryTree import BinaryTree
from ...NavigationDemoLogParser import NavigationDemoLogParser

class RoadGraph(object):
	"""
	Representation of the complete road graph associated functions for making features
	"""
	def __init__(self, mapFile: str, processAtConstruction = True):
		"""
		Constructor
		@param mapFile:					file name of the OSM map file
		@param processAtConstruction:	used by subclass calls to the constructor to prevent immediate computation of graph
		"""
		self.OSMMap: OSMParser.OpenStreetMap = OSMParser.OpenStreetMap(mapFile, False, False)
		self.graph: Optional[networkx.Graph] = None						# networkx representation from OSM graph
		self.nodePositions: Optional[numpy.ndarray] = None				# coordinates of all nodes
		self.connectivity: Optional[numpy.ndarray] = None				# connectivity at each stage of graph simplification, and also total connectivity
		self.edgeIndices: Optional[numpy.ndarray] = None				# like the full connectivity, but holds edge indices as values and -1 for not connected
		self.baseConnectivity: Optional[numpy.ndarray] = None			# connectivity of the base graph (use to keep stuff across methods)
		self.children: Optional[numpy.ndarray] = None					# children of each node
		self.nodesInUse: Optional[numpy.ndarray] = None					# at each step in simplification, which nodes are in use
		self.tree: Optional[BinaryTree] = None							# binary tree representation of node simplification hierarchy
		self.edgeCoordinates: Optional[numpy.ndarray] = None			# coords of ends of edges
		self.edgeNodes: Optional[numpy.ndarray] = None  				# node IDs of edges
		self.edgeOrientations: Optional[numpy.ndarray] = None			# orientation of edges
		self.nodesInNode: Optional[numpy.ndarray] = None				# number of leaf nodes in each node
		self.clustering: Optional[AgglomerativeClustering] = None		# clustering object
		self.edgesBetweenNodes: Dict[int, Dict[int, List[int]]] = {}	# cached results from FindAllEdgesBetweenNodes

		if processAtConstruction:
			self.MakeRoadGraph()
			self.ClusterRoadGraph()
			self.BuildSuperEdges()
			self.MakeGraphBinaryTree()
		

	def MakeRoadGraph(self):
		"""
		Makes a networkx graph from an OSM map
		"""
		self.graph = networkx.Graph()

		for node in self.OSMMap.nodes.keys():
			self.graph.add_node(node)

		pathIDs = self.OSMMap.paths.keys()
		for path in pathIDs:
			nodesInPath = self.OSMMap.paths[path].nodes
			for i in range(len(nodesInPath) - 1):
				n1 = nodesInPath[i]
				n2 = nodesInPath[i + 1]
				if n1 != n2:
					length = numpy.linalg.norm(numpy.array(self.OSMMap.nodes[n1]) - numpy.array(self.OSMMap.nodes[n2]))
					self.graph.add_edge(n1, n2, weight = length)


	def ClusterRoadGraph(self):
		"""
		Agglomeratively cluster the nodes and edges in the graph
		Assumes OSM map nodes are indexed from 0 without any breaks
		"""
		pairwiseDistances = {k: v for (k, v) in ShortestPaths.all_pairs_dijkstra_path_length(self.graph, weight = 'weight')}

		# convert the dictionary to a matrix
		distanceMatrix = numpy.zeros([self.OSMMap.nNodes, self.OSMMap.nNodes])
		for n1 in range(self.OSMMap.nNodes):
			for n2 in range(self.OSMMap.nNodes):
				distanceMatrix[n1, n2] = pairwiseDistances[n1][n2]

		self.baseConnectivity= numpy.zeros_like(distanceMatrix)
		for path in self.graph.edges:
			self.baseConnectivity[path[0], path[1]] = 1
			self.baseConnectivity[path[1], path[0]] = 1

		self.nodePositions = numpy.zeros([self.OSMMap.nNodes, 2])
		for node in self.OSMMap.nodes.keys():
			self.nodePositions[node, :] = self.OSMMap.nodes[node]

		self.clustering = AgglomerativeClustering(connectivity = self.baseConnectivity,
											 	  linkage = 'ward')
		self.clustering.fit(self.nodePositions)


	def BuildSuperEdges(self):
		"""
		Build super edges using clustering results
		@return:
		"""
		# generate graph at each step in process
		nSteps = self.clustering.children_.shape[0]

		# records positions of new nodes
		self.nodePositions = numpy.vstack((self.nodePositions, numpy.zeros_like(self.clustering.children_)))

		# connectivity at each step, 0th is original graph
		self.connectivity = numpy.zeros([self.nTotalNodes, self.nTotalNodes, nSteps + 2])
		self.connectivity[:self.nBaseNodes, :self.nBaseNodes, 0] = self.baseConnectivity

		# active nodes at each step
		self.nodesInUse = numpy.zeros([self.nTotalNodes, nSteps + 1])
		self.nodesInUse[:self.OSMMap.nNodes, 0] = 1

		# things to force node collapse level ordering
		self.nodesInNode = numpy.zeros(self.nTotalNodes)  # for weighted averaging of position
		self.nodesInNode[:self.OSMMap.nNodes] = 1
		self.children = numpy.vstack((numpy.ones([self.OSMMap.nNodes, 2]) * -1, self.clustering.children_)).astype(numpy.int32)

		# record changes at each step
		for step in range(1, nSteps + 1):  # because 0th is the start connectivity
			self.connectivity[:, :, step] = self.connectivity[:, :, step - 1].copy()
			self.nodesInUse[:, step] = self.nodesInUse[:, step - 1].copy()

			node = step + self.OSMMap.nNodes - 1  # new node indices start after the original nodes
			child1 = self.children[node, 0]
			child2 = self.children[node, 1]

			# node positions are an average of all child nodes
			self.nodePositions[node, :] = (self.nodePositions[child1, :] * self.nodesInNode[child1] + self.nodePositions[child2, :] * self.nodesInNode[child2])
			self.nodesInNode[node] = self.nodesInNode[child1] + self.nodesInNode[child2]
			self.nodePositions[node, :] /= self.nodesInNode[node]
			self.nodesInUse[node, step] = 1
			for child in [child1, child2]:
				self.connectivity[node, :, step] += self.connectivity[child, :, step]
				self.connectivity[:, node, step] += self.connectivity[:, child, step]
				self.connectivity[child, :, step] = 0
				self.connectivity[:, child, step] = 0
				self.nodesInUse[child, step] = 0
		self.connectivity[:, :, -1] = numpy.sum(self.connectivity, 2)
		self.connectivity[self.connectivity > 1] = 1

		# matrices for base edges and also edge indices
		# this will be useful for finding the closest edge later
		# edges are indexed by increasing node IDs using the connectivity matrix, prioritising base edges
		for i in range(self.nTotalNodes):
			self.connectivity[i, i, -1] = 0 # zero out self connections
		totalEdges = int(numpy.sum(self.connectivity[:, :, -1] > 0) / 2)
		self.edgeIndices = -1 * numpy.ones([self.nTotalNodes, self.nTotalNodes], dtype = numpy.int32)
		self.edgeNodes = numpy.zeros([totalEdges, 2], dtype = numpy.int32)
		self.edgeCoordinates = numpy.zeros([totalEdges, 2, 2]) # end node coords index [edge, (x, y), (start, end)]
		edgeIndex = 0
		# base edges
		for n1 in range(0, self.OSMMap.nNodes - 1):
			for n2 in range(n1 + 1, self.OSMMap.nNodes):
				if self.baseConnectivity[n1, n2] > 0:
					self.edgeNodes[edgeIndex, :] = [n1, n2]
					self.edgeCoordinates[edgeIndex, :, 0] = self.nodePositions[n1, :]
					self.edgeCoordinates[edgeIndex, :, 1] = self.nodePositions[n2, :]
					self.edgeIndices[n1, n2] = edgeIndex
					self.edgeIndices[n2, n1] = edgeIndex
					edgeIndex += 1
		# super edges
		for n1 in range(self.nTotalNodes - 1):
			n2Start = n1 + 1
			if n2Start < self.OSMMap.nNodes:
				n2Start = self.OSMMap.nNodes
			for n2 in range(n2Start, self.nTotalNodes):
				if self.connectivity[n1, n2, -1] > 0:
					self.edgeNodes[edgeIndex, :] = [n1, n2]
					self.edgeCoordinates[edgeIndex, :, 0] = self.nodePositions[n1, :]
					self.edgeCoordinates[edgeIndex, :, 1] = self.nodePositions[n2, :]
					self.edgeIndices[n1, n2] = edgeIndex
					self.edgeIndices[n2, n1] = edgeIndex
					edgeIndex += 1
		# calculate base edge orientations
		self.edgeOrientations = self.edgeCoordinates[:, :, 0] - self.edgeCoordinates[:, :, 1]
		self.edgeOrientations.squeeze()
		for i in range(self.edgeOrientations.shape[0]):
			self.edgeOrientations[i, :] /= numpy.linalg.norm(self.edgeOrientations[i, :])


	@property
	def nBaseNodes(self) -> int:
		"""
		Number of base nodes
		@return:
		"""
		return len(self.graph.nodes)


	@property
	def nTotalNodes(self) -> int:
		"""
		Total number of nodes
		@return:
		"""
		return self.nodePositions.shape[0]


	@property
	def nBaseEdges(self) -> int:
		"""
		Number of base edges
		@return:
		"""
		return len(self.graph.edges)


	@property
	def nTotalEdges(self) -> int:
		"""
		Total number of edges
		@return:
		"""
		return self.edgeNodes.shape[0]


	def GetFeatureNames(self) -> List[str]:
		"""
		Gets list of names for the edge-based features
		@return:
		"""
		out = []
		for i in range(self.nBaseEdges):
			out.append('Road Graph base edge {}'.format(i))
		for i in range(self.nTotalEdges - self.nBaseEdges):
			out.append('Road Graph super edge {}'.format(i))
		return out


	def MakeGraphBinaryTree(self):
		"""
		Builds a BinaryTree object of the graph node agglomeration from the list of children
		"""
		self.tree = BinaryTree()
		for node in range(self.children.shape[0] - 1):
			c1 = None if self.children[node, 0] < 0 else self.children[node, 0]
			c2 = None if self.children[node, 1] < 0 else self.children[node, 1]
			self.tree.AddNode(node, c1, c2)
		self.tree.AddNode(self.children.shape[0] - 1, self.children[-1, 0], self.children[-1, 1], True)


	def FindClosestEdge(self, point: Tuple[float, float], orientation: Optional[Tuple[float, float]] = None,
						tolerance: int = 45, constraints: Optional[List[int]] = None, baseOnly = True) -> int:
		"""
		Finds the closest edge to a point. Optionally, cloesest edge within a certain orientation also
		if given the view vector
		@param point: 		(x, y) coords of the point
		@param orientation:	view vector
		@param tolerance:	max allowable orientation difference between edge and view vector in degrees
		@param constraints:	if provided, will only look at these edges
		@param baseOnly:	look only at base edges?
		@return: index of closet edge
		"""

		lengths = (self.edgeCoordinates[:, :, 0] - self.edgeCoordinates[:, :, 1]) ** 2
		lengths = lengths.sum(1)

		# project to a parametrically defined point on the segment
		d1 = point - self.edgeCoordinates[:, :, 0]
		d2 = self.edgeCoordinates[:, :, 1] - self.edgeCoordinates[:, :, 0]
		t = numpy.divide(numpy.multiply(d1, d2).sum(1), lengths)
		t = t[:, numpy.newaxis]
		# limit project to be on the segment
		t[t > 1] = 1
		t[t < 0] = 0

		projection = self.edgeCoordinates[:, :, 0] + numpy.hstack((t, t)) * (self.edgeCoordinates[:, :, 1] - self.edgeCoordinates[:, :, 0])

		# calc distance to projection
		distances = projection - point
		distances = distances ** 2
		distances = distances.sum(1)

		if baseOnly:
			distances = distances[:self.nBaseEdges]

		if constraints is not None:
			for edge in range(len(distances)):
				if edge not in constraints:
					distances[edge] = numpy.inf

		# ignore edges with large orientation differences
		if orientation is not None:
			rotationDiff = numpy.abs(numpy.dot(self.edgeOrientations, orientation[:, numpy.newaxis])).squeeze()
			distances[rotationDiff < numpy.cos(numpy.deg2rad(tolerance))] = numpy.inf

		return numpy.argmin(distances)


	def AreEdgesContiguous(self, edge1: int, edge2: int) -> int:
		"""
		Checks if two base edges connect
		@param edge1: id of first edge
		@param edge2: id of second edge
		@return: ID of node connecting them, -1 if none
		"""
		nodes1 = set(self.edgeNodes[edge1, :].tolist())
		nodes2 = set(self.edgeNodes[edge2, :].tolist())
		intersection = list(nodes1.intersection(nodes2))
		if len(intersection) > 0:	# idk how this will behave when gaven the same edge twice
			return intersection[0]
		else:
			return -1


	def FindBridgingEdge(self, edge1: int, edge2: int) -> int:
		"""
		For two unconnected edges, check if there is a third edge that connects them
		@param edge1: 	first edge
		@param edge2: 	second edge
		@return: 	index of third edge that connects them, or -1 if there is no connecting edge
		"""
		nodes1 = set(self.edgeNodes[edge1, :].tolist())
		nodes2 = set(self.edgeNodes[edge2, :].tolist())
		for n1 in nodes1:
			for n2 in nodes2:
				if (self.edgeIndices[n1, n2] > 0):
					return self.edgeIndices[n1, n2]
		return -1


	def FindClosestNode(self, point: Tuple[float, float], enforceEdge: bool = True) -> int:
		"""
		Finds the closest base node to a point
		@param point:		x, y coords of point
		@param enforceEdge:	enforce the node to be on the closest edge?
		@return: node index
		"""
		if enforceEdge:
			edge = self.FindClosestEdge(point)
			distances = [((self.edgeCoordinates[edge, :, 0] - point) ** 2).sum(),
						 ((self.edgeCoordinates[edge, :, 1] - point) ** 2).sum()]
			return self.edgeNodes[edge, 0] if (distances[0] < distances[1]) else self.edgeNodes[edge, 1]
		else:
			distances = self.nodePositions[:len(self.OSMMap.nodes.keys()), :] - point
			distances = distances ** 2
			distances = distances.sum(1)
			return numpy.argmin(distances)


	def FindClosestNodes(self, points: numpy.ndarray, collapse = False,
						 enforceEdge: bool = True) -> List[int]:
		"""
		Finds the closest base nodes to a series of points
		@param points: 		list of points in [point, (x, y)]
		@param collapse:	collapse identical nodes in sequence
		@param enforceEdge:	enforce the node to be on the closest edge?
		@return: list of closes base node indices
		"""
		nodes = []
		for i in range(points.shape[0]):
			closest = self.FindClosestNode(points[i, :], enforceEdge)
			if collapse and (len(nodes) > 0) and (closest == nodes[-1]):
				continue
			nodes.append(closest)
		return nodes


	def FindClosestEdges(self, points: numpy.ndarray, orientation: Optional[numpy.ndarray] = None,
						 tolerance = 45, node = True, contiguous = True, baseOnly = True) -> List[int]:
		"""
		Finds the closest edges to a series of points.
		optionally, if orientation is provided, finds the closest edges that are aligned with the view vector
		PYTHON Y U NO OVERLOAD
		@param points: 		list of points in [point, (x, y)]
		@param orientation:	orientation at each point in as a view vector
		@param tolerance:	maximum divergence between view vector and edge direction in degrees
		@param node:		use closest nodes to constrain possible edges?
		@param contiguous:	require the edge sequence to be contiguous? tries to fix those spurious edges
		@param baseOnly:	look only at base edges?
		@return: list of closest edge indices
		"""
		if orientation is not None:
			if orientation.shape[0] != points.shape[0]:
				raise ValueError('orientation and point count mismatch')
			# enforce unit vector
			for point in range(orientation.shape[0]):
				orientation[point, :] /= numpy.linalg.norm(orientation[point, :])

		closest = []
		edges = None
		if node:
			edges = self.FindEdgesForNodeSequence(self.FindClosestNodes(points[:, :2], True), False)
			# because in case it's too close to the second-to-last edge's terminal node, the last edge might not register
			edges.append(self.FindClosestEdge(points[-1, :]))
		for point in range(points.shape[0]):
			closest.append(self.FindClosestEdge(points[point, :],
												orientation[point, :] if orientation is not None else None,
												tolerance, edges, baseOnly))

		if contiguous:
			# two-step look ahead to check for contiguity
			for i in range(len(closest) - 5):	# do not go to end because last one is unconnected
				if not (self.AreEdgesContiguous(closest[i + 1], closest[i + 2]) > -1
						and self.AreEdgesContiguous(closest[i + 2], closest[i + 3]) > -1):
					closest[i + 1] = closest[i]
			# two-step look back
			for i in range(len(closest) - 1, 5, -1):
				if not (self.AreEdgesContiguous(closest[i - 1], closest[i - 2]) > -1
						and self.AreEdgesContiguous(closest[i - 2], closest[i - 3]) > -1):
					closest[i - 1] = closest[i]

		return closest


	def FindAllEdgesBetweenNodes(self, node1: int, node2: int) -> List[int]:
		"""
		Find all edges between two nodes and their supernodes
		@param node1: node 1,
		@param node2: node 2
		@return: list of edge indices
		"""
		if node1 == node2:
			return []

		# smaller node index goes first
		# because I don't want to deal with mirroring
		first = node1 if node1 < node2 else node2
		second = node2 if node1 < node2 else node1

		if (first in self.edgesBetweenNodes.keys()):
			if (second in self.edgesBetweenNodes[first].keys()):
				return self.edgesBetweenNodes[first][second]
		else:
			self.edgesBetweenNodes[first] = {}

		node1Parents = self.tree.GetParents(first)
		node2Parents = self.tree.GetParents(second)
		edges = []
		for n1 in [node1] + node1Parents:
			for n2 in [node2] + node2Parents:
				if self.edgeIndices[n1, n2] > -1:
					edges.append(self.edgeIndices[n1, n2])
		self.edgesBetweenNodes[first][second] = edges
		return edges


	def FindEdgesForNodeSequence(self, nodes: List[int], superEdges: bool = True,
								 collapseSuperEdgeSets: bool = True) -> [List[Set[int]], List[int]]:
		"""
		Given a sequence of terminal nodes, find all edges and optionally superedges that connect them
		and which ones are active at each node
		@param nodes: 					list of terminal nodes
		@param superEdges:				also find superedges?
		@param collapseSuperEdgeSets:	if false, returns the list of edges active at each node, if true, just lists alle dges
		@return: list of edge indices for each node if superedges, if not, just the base edges that connect the nodes
		"""
		edgeList = []
		if (superEdges):	# this does not need a look-ahead because it is cumulative and there is a thing in find all edges to deal with the same node repeated
			for n1 in range(len(nodes) - 1):
				thisNode = []
				for n2 in range(1, len(nodes)):
					thisNode += self.FindAllEdgesBetweenNodes(nodes[n1], nodes[n2])
				if collapseSuperEdgeSets:
					for e in thisNode:
						if e not in edgeList:
							edgeList.append(e)
				else:
					edgeList.append(set(thisNode))
			edgeList.append(edgeList[-1]) # make up for off-by-one
		else:
			counter = 1
			for n in range(len(nodes) - 1):
				if (nodes[n] != nodes[n + 1]):	# look ahead to the one where there's a different node
					for i in range(counter):
						edgeList.append(self.edgeIndices[nodes[n], nodes[n + 1]])
					counter = 1
				else: counter += 1
			for i in range(counter):
				edgeList.append(edgeList[-1])
		return edgeList


	def FindNodesForEdgeSequence(self, edges: List[int], bridgeDiscontinuities: bool = True) -> List[int]:
		"""
		Given a set of edges, find the node sequence that they traverse
		Unfortunately cannot deal with temporal information in the sense of repeated edges
		@param edges: 					list of edge IDs
		@param bridgeDiscontinuities:	when two edges are not contiguous, try to find an edge that connects the two??
		@return: list of node IDs in same orientation as edge IDs
		"""
		# determine which node is the start, i.e. the one not shared with the 2nd edge
		if len(edges) < 2:
			return self.edgeNodes[edges[0], :].tolist()

		secondNode = self.AreEdgesContiguous(edges[0], edges[1])
		if secondNode < 0:
			if (not bridgeDiscontinuities):
				raise ValueError('Edges at indices 0 (edges {}) and 1 (edge {}) are not contiguous'.format(edges[0], edges[1]))
			else:
				bridgingEdge = self.FindBridgingEdge(edges[0], edges[1])
				if (bridgingEdge < 0):
					raise ValueError('Could not find bridging edge for edges at indices 0 and 1 (edges {} & {})'.format(edges[0], edges[1]))
				bridgedList = [edges[0], bridgingEdge] + edges[1:]
				print('Bridged edges at indices 0 and 1 (edges {} & {}) with edge {}'.format(edges[0], edges[1], bridgingEdge))
				return self.FindNodesForEdgeSequence(bridgedList, bridgeDiscontinuities)
		firstNode = self.edgeNodes[edges[0], 1] if secondNode == self.edgeNodes[edges[0], 0] else self.edgeNodes[edges[0], 0]
		nodes = [firstNode, secondNode]
		# for each edge, get node shared with next edge
		for i in range(1, len(edges) - 1):
			nextNode = self.AreEdgesContiguous(edges[i], edges[i + 1])
			if nextNode < 0:
				if (not bridgeDiscontinuities):
					raise ValueError('Edges at indices {} (edge {}) and {} (edge {}) are not contiguous'.format(i, edges[i], i + 1, edges[i + 1]))
				else:
					bridgingEdge = self.FindBridgingEdge(edges[i], edges[i + 1])
					if (bridgingEdge < 0):
						raise ValueError('Could not find bridging edge for edges at indices {} and {} (edges {} & {})'.format(i, i + 1, edges[i], edges[i + 1]))
					bridgedList = edges[:i] + [bridgingEdge] + edges[i:]
					print('Bridged edges at indices {} and {} (edges {} & {}) with edge {}'.format(i, i + 1, edges[i], edges[i + 1], bridgingEdge))
					return self.FindNodesForEdgeSequence(bridgedList, bridgeDiscontinuities)
			nodes.append(nextNode)
		# determine last node, i.e. the one that is not shared
		lastNode = nodes[-1]
		nodes.append(self.edgeNodes[edges[-1], 1] if lastNode == self.edgeNodes[edges[-1], 0] else self.edgeNodes[edges[-1], 0])
		return nodes


	def FindSuperEdgesForEdgeSequence(self, edges: List[int], bridgeDiscontinuities: bool = True) -> List[Set[int]]:
		"""
		Given a set of base edges, find the super edges.
		Can deal with temporal information in the sense of repeated edges.
		@param edges: 					list of edge IDs
		@param bridgeDiscontinuities:	bridge unconnected edges in sequence?
		@return: a set of edge IDs for each edge in edges
		"""
		superedges = []
		computedSequences = {}	# reduce re-computations of same sequence
		for i in range(len(edges) - 1):
			# really dumb, but at every TR, collapse the temporal information into the future
			edgesToBeTraversed = [edges[i]]
			for j in range(i + 1, len(edges)):
				if edges[j] != edgesToBeTraversed[-1]:
					edgesToBeTraversed.append(edges[j])
			sequence = ' '.join([str(e) for e in edgesToBeTraversed])
			if sequence in computedSequences.keys():
				superedges.append(computedSequences[sequence])
			elif (len(edgesToBeTraversed) == 1):
				superedges.append({edgesToBeTraversed[0]})
			else:
				nodes = self.FindNodesForEdgeSequence(edgesToBeTraversed, bridgeDiscontinuities)
				metaedge = self.FindEdgesForNodeSequence(nodes)
				metaedge.append(edges[-1])		# include lase base edge
				metaedge = set(metaedge)
				superedges.append(metaedge)
				computedSequences[sequence] = metaedge
		superedges.append({edges[-1]}) 			# last one is just a base edge
		return superedges


	def MakeEdgeFeatures(self, parser: NavigationDemoLogParser, nTRs: Optional[int] = None,
						 useFrames: bool = True, bridgeDiscontinuities: bool = True):
		"""
		Makes a feature matrix of edges
		@param parser:					log parser
		@param nTRs: 					number of TRs, None to let log figure itself out
		@param useFrames:				use frame-wise position instead of average TR positions?
		@param bridgeDiscontinuities:	bridge unconnected edges in sequence?
		@return: TR x edge feature matrix
		"""
		destinations = parser.RawDestinations(nTRs) if useFrames else parser.GetDestinations(nTRs)
		positions = parser.RawPlayerPositions(nTRs) if useFrames else parser.GetPlayerPositions(nTRs)

		if nTRs is None:
			nTRs = parser.nTRs

		starts = []	# starts and ends of navigation sequences
		ends = []
		for i in range(1, len(destinations)):
			if destinations[i] > -1 and destinations[i - 1] == -1:
				starts.append(i)
			elif destinations[i] == -1 and destinations[i - 1] > -1:
				ends.append(i)
		if destinations[-1] > -1:
			ends.append(len(destinations) - 1)

		baseEdges = self.FindClosestEdges(positions[:, :2])

		# edge case if last TR is beginning of a sequence, we just skip it for now
		if (starts[-1] == len(destinations) - 1):
			starts = starts[:-1]
			ends = ends[:-1]

		metaSequences = []
		for segment in range(len(starts)):
			start = starts[segment]
			end = ends[segment]
			metaSequence = self.FindSuperEdgesForEdgeSequence(baseEdges[start:end], bridgeDiscontinuities)
			# because of loops, clean out any spurious base edges found that aren't actually used
			cleaned = []
			for TR in range(len(metaSequence)):
				remaining = baseEdges[(starts[segment] + TR):ends[segment]]
				thisSet = []
				for edge in metaSequence[TR]:
					if edge >= self.nBaseEdges or edge in remaining:
						thisSet.append(edge)
				cleaned.append(set(thisSet))
			metaSequences.append(cleaned)

		features = numpy.zeros([nTRs, self.nTotalEdges])
		for TR in range(nTRs):				# fill out base edges
			if (useFrames):
				start = int(parser.FPS * 2.0045 * TR)
				end = int(start + parser.FPS * 2.0045)
				for frame in range(start, end):
					features[TR, baseEdges[frame]] = 1
			else:
				features[TR, baseEdges[TR]] = 1
		for segment in range(len(starts)):	# fill out meta edges during navigation
			if (useFrames):
				for frame in range(starts[segment], ends[segment]):
					TR = int(frame / (parser.FPS * 2.0045))
					for e in metaSequences[segment][frame - starts[segment]]:
						features[TR, e] = 1
			else:
				for TR in range(starts[segment], ends[segment]):
					for e in metaSequences[segment][TR - starts[segment]]:
						features[TR, e] = 1

		return features