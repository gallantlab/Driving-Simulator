from os import path
from .RoadGraph import RoadGraph, OSMParser

folder = path.split(__file__)[0]
ROAD_GRAPH_FILE = path.join(folder, 'town_medium_osm.xml')

def GetTownGraph() -> RoadGraph:
	"""
	Loads a graph object for the town
	@return:
	"""
	return RoadGraph(ROAD_GRAPH_FILE)