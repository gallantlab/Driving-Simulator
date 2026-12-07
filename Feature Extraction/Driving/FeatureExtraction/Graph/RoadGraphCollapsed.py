import numpy
import networkx
from networkx.algorithms import shortest_paths as ShortestPaths
from typing import Optional, Dict, List
from .RoadGraph import RoadGraph, AgglomerativeClustering

class RoadGraphCollapsed(RoadGraph):
	"""
	Road graph in which curved roads are collapsed into a single edge before being processed by graph algorithms
	"""
	def __init__(self, mapFile: str):
		"""
		Constructor
		@param mapFile:		file name of the OSM map file
		"""
		super().__init__(mapFile, False)
		self.edgeToCollapsedEdge: Optional[numpy.ndarray] = None	# map from base edge index to collapsed edge index

		self.collapsedConnectivity: Optional[numpy.ndarray] = None	# connectivity matrix for collapsed graph
		self.collapsedDistance: Optional[numpy.ndarray] = None		# distance matrix for collapsed graph

		self.edgeMapping: Dict[int, int] = {}						# mapping from original edges (key) to collapsed edges
		self.edgeMappingReverse: Dict[int, List[int]] = {}			# mapping from collapsed edges (key) to original edges
		self.newEdgeNodes: Dict[int, List[int]] = {}				# which original nodes went into each new edge
		self.collapsedNodes: Optional[numpy.ndarray] = None			# mapping from original base nodes (index) to new base nodes, -1 for removed
		self.collapsedGraph: Optional[networkx.Graph] = None		# graph object for the collapsed graph

		self.MakeRoadGraph()
		self.ClusterRoadGraph()
		self.MakeGraphBinaryTree()


	def MakeRoadGraph(self):
		"""
		Builds both the regular graph and the collapsed graph
		@return:
		"""
		super().MakeRoadGraph()

		# do the collapse
		pairwiseUncollapsedDistances = {k: v for (k, v) in ShortestPaths.all_pairs_dijkstra_path_length(self.graph, weight = 'weight')}

		# convert the dictionary to a matrix
		distanceMatrix = numpy.zeros([self.OSMMap.nNodes, self.OSMMap.nNodes])
		for n1 in range(self.OSMMap.nNodes):
			for n2 in range(self.OSMMap.nNodes):
				distanceMatrix[n1, n2] = pairwiseUncollapsedDistances[n1][n2]

		# create original edge IDs
		connectivity = numpy.ones_like(distanceMatrix) * -1
		currentID = 0
		for path in self.graph.edges:
			connectivity[path[0], path[1]] = 1
			connectivity[path[1], path[0]] = 1
		for n1 in range(self.OSMMap.nNodes - 1):
			for n2 in range(n1 + 1, self.OSMMap.nNodes):
				if connectivity[n1, n2] > -1:
					connectivity[n1, n2] = currentID
					connectivity[n2, n1] = currentID
					currentID += 1
				else:
					connectivity[n1, n2] = numpy.nan
					connectivity[n2, n1] = numpy.nan

		self.collapsedDistance = distanceMatrix.copy()
		collapsedNodes = {}			# key is id of new edge, value is a list of nodes
		collapsedEdges = {}			# key is id of new edge, value is a list of edges
		newEdgeLengths = {}			# key is id of new edge, value is a float, sum edge lengths
		nextEdgeID = -1				# use negative numbers to indicate new edges
		for node in range(self.nBaseNodes):
			if numpy.isfinite(connectivity[node, :]).sum() != 2:
				continue
			ends = numpy.nonzero(numpy.isfinite(connectivity[node, :]))[0]
			n1 = ends[0]
			n2 = ends[1]

			# check if this node is on a semi-collapsed edge
			newEdgeID = connectivity[node, n1]
			if newEdgeID >= 0:
				newEdgeID = connectivity[node, n2]
			if newEdgeID >= 0:
				newEdgeID = nextEdgeID
				nextEdgeID -= 1

			# record which edge this node and its edges are collapsed into
			if newEdgeID not in collapsedNodes.keys():
				collapsedNodes[newEdgeID] = []
				collapsedEdges[newEdgeID] = []
				newEdgeLengths[newEdgeID] = 0
			collapsedNodes[newEdgeID].append(node)
			collapsedEdges[newEdgeID].append(connectivity[node, n1])
			collapsedEdges[newEdgeID].append(connectivity[node, n2])

			# collapse, and add/extend new edge
			for n in [n1, n2]:
				newEdgeLengths[newEdgeID] += distanceMatrix[node, n]
				connectivity[node, n] = numpy.nan
				connectivity[n, node] = numpy.nan
			connectivity[n1, n2] = newEdgeID
			connectivity[n2, n1] = newEdgeID

		# convert temporary negative indices to positive indices in collapsed
		edgeID = 0
		for n1 in range(self.OSMMap.nNodes - 1):
			for n2 in range(n1 + 1, self.OSMMap.nNodes):
				if numpy.isfinite(connectivity[n1, n2]):
					if connectivity[n1, n2] < 0:
						collapsedEdges[edgeID] = collapsedEdges[connectivity[n1, n2]]
						collapsedNodes[edgeID] = collapsedNodes[connectivity[n1, n2]]
					else:
						self.edgeMapping[connectivity[n1, n2]] = edgeID
						self.edgeMappingReverse[edgeID] = connectivity[n1, n2]
					connectivity[n1, n2] = edgeID
					connectivity[n2, n1] = edgeID
					edgeID += 1

		# fill in rest of mapping
		for newEdge in collapsedEdges.keys():
			if (newEdge >= 0):
				for oldEdge in collapsedEdges[newEdge]:
					self.edgeMapping[oldEdge] = newEdge
				self.edgeMappingReverse[newEdge] = collapsedEdges[newEdge]
				self.newEdgeNodes[newEdge] = collapsedNodes[newEdge]

		# delete nodes
		nodesToRemove = []
		for edge in self.newEdgeNodes.keys():
			nodesToRemove += self.newEdgeNodes[edge]

		self.collapsedNodes = numpy.ones(connectivity.shape[0]) * -1
		newNodeID = 0
		for i in range(len(self.collapsedNodes)):
			if i not in nodesToRemove:
				self.collapsedNodes[i] = newNodeID
				newNodeID += 1

		self.collapsedConnectivity = numpy.delete(connectivity, nodesToRemove, 0)
		self.collapsedConnectivity = numpy.delete(self.collapsedConnectivity, nodesToRemove, 1)
		self.collapsedConnectivity[numpy.isinf(self.collapsedConnectivity)] = -1
		self.collapsedDistance = numpy.delete(distanceMatrix, nodesToRemove, 0)
		self.collapsedDistance = numpy.delete(self.collapsedDistance, nodesToRemove, 1)


	@property
	def nBaseNodes(self) -> int:
		"""
		Number of collapsed base nodes
		@return:
		"""
		return self.collapsedDistance.shape[0]


	@property
	def nBaseEdges(self) -> int:
		"""
		Number of collapsed base edges
		@return:
		"""
		return int(numpy.sum(self.collapsedConnectivity > -1) / 2)


	def ClusterRoadGraph(self):
		"""
		Agglomeratively cluster the simplified graph
		@return:
		"""
		self.nodePositions = numpy.zeros([self.nBaseNodes, 2])
		for node in self.OSMMap.nodes.keys():
			index = self.collapsedNodes[node]
			if index > -1:
				self.nodePositions[index, :] = self.OSMMap.nodes[node]

		self.clustering = AgglomerativeClustering(connectivity = self.baseConnectivity,
												  affinity = 'precomputed')
		self.clustering.fit(self.collapsedDistance)